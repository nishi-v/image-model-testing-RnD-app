from datetime import datetime
from zoneinfo import ZoneInfo
import html
import hashlib
import io
import json
import os
import re
import sys
import time
from pathlib import Path
import streamlit as st
from PIL import Image, ImageOps


@st.cache_resource(show_spinner=False)
def _loaded_module_times():
    return {}


def _drop_stale_modules():
    """Streamlit can miss edits to app/ files (e.g. under WSL /mnt/c) and keep running the old code.
    If any project module changed on disk, unload them so the imports below load the current code.
    app.jobs stays loaded so running generations are not lost."""
    seen = _loaded_module_times()
    project = [name for name in list(sys.modules) if name == 'main' or name.startswith('app.')]
    changed = False
    for name in project:
        try:
            mtime = os.path.getmtime(sys.modules[name].__file__)
        except (AttributeError, TypeError, OSError, KeyError):
            continue
        changed = changed or seen.get(name, mtime) != mtime
        seen[name] = mtime
    if changed:
        for name in project:
            if name != 'app.jobs':
                sys.modules.pop(name, None)
                # `from app import x` reads the package attribute, so drop that reference too.
                parent, _, child = name.rpartition('.')
                if parent in sys.modules and getattr(sys.modules[parent], child, None) is not None:
                    delattr(sys.modules[parent], child)
        seen.clear()


_drop_stale_modules()

from app.prompt_service import build_prompt, GARMENT_SLOTS
from app.models import MODELS
from app.catalog import load_catalog, user_images
from app.previews import show_catalog_preview
from app.session_store import restore_session, save_runs, save_state, list_sessions, open_session, store_run
from app import jobs, tracing
from app.image_viewer import image_viewer
from app.vto_backend import image_size
from main import run_generation
from app.billing import fetch_request_billing, fetch_unit_price, units_cost
from app.response_details import usage_fields, token_counts, cost_rows

st.set_page_config(page_title='VTO model comparison', layout='wide')
st.title('Garment try-on · model testing')
st.caption('Compare Vertex Nano Banana 3 and fal image-edit models using the Women VTO prompts.')

# Restores runs, live log and selections after a page refresh (same ?session= URL).
restore_session()


def render_live_log():
    text = '\n'.join(f"[{entry['time']}]  {entry.get('message') or entry.get('event')}"
                     for entry in st.session_state.activity_log)
    st.html(f"""
        <style>
        .vto-live-log {{position:fixed;right:18px;top:65px;z-index:1000100;
            background:#171b24;color:#f2f2f2;border:1px solid #555;
            border-radius:8px;padding:10px;max-width:calc(100vw - 36px);}}
        .vto-live-log[open] {{inset:60px 16px 16px 16px;width:auto;
            max-width:none;box-sizing:border-box;padding:20px;
            box-shadow:0 0 0 100vmax rgba(0,0,0,.6);}}
        .vto-live-log summary {{cursor:pointer;font-weight:600;font-size:16px;}}
        .vto-live-log[open] summary::after {{content:' — click to close';color:#a8caff;}}
        .vto-live-log pre {{height:calc(100dvh - 190px);overflow:auto;white-space:pre-wrap;
            overflow-wrap:anywhere;font:14px/1.65 ui-monospace,monospace;
            background:#10141c;border:1px solid #394253;border-radius:6px;
            padding:16px;box-sizing:border-box;tab-size:2;}}
        </style>
        <details class="vto-live-log">
          <summary>Live log ({len(st.session_state.activity_log)})</summary>
          <pre>{html.escape(text or 'Selections and generation progress appear here.')}</pre>
        </details>
    """)


def record_activity(message):
    """Append a short human-readable line; prompts and provider responses stay out of the live log."""
    st.session_state.activity_log.append({
        'time': datetime.now(ZoneInfo('Asia/Kolkata')).strftime('%H:%M:%S'),
        'message': message,
    })
    save_state()


def track_selection(name, value, message):
    snapshot = json.dumps(value, sort_keys=True, default=str)
    previous = st.session_state.setdefault('activity_selections', {})
    if previous.get(name) != snapshot:
        previous[name] = snapshot
        if message:
            record_activity(message)


# Backend progress events shown in the live log; anything else (provider logs, usage, timings) is omitted.
FAL_STATUS_MESSAGES = {'Queued': 'Queued at fal…', 'InProgress': 'Generating image…', 'Completed': 'fal finished generating'}


def progress_message(entry, input_count):
    event, details = entry.get('event'), entry.get('details') or {}
    if event == 'upload_completed':
        return f"Uploaded image {details.get('image_number')} of {input_count}"
    if event == 'vertex_request_started':
        return 'Sent to Vertex AI, generating image…'
    if event == 'fal_submitted':
        return f"Submitted to fal (request {str(details.get('request_id', ''))[:8]})"
    if event == 'fal_status':
        return FAL_STATUS_MESSAGES.get(details.get('status'))
    return None

secrets_error = None
try:
    secret = st.secrets.get('FAL_KEY', '')
except Exception as exc:
    # e.g. a TOML syntax error after editing secrets.toml; the message gives the line, not secret values.
    secret = ''
    secrets_error = f'{type(exc).__name__}: {exc}'
key = secret or os.environ.get('FAL_KEY', '')
if key:
    os.environ['FAL_KEY'] = key

try:
    billing_key = st.secrets.get('FAL_BILLING_KEY', '') or os.environ.get('FAL_BILLING_KEY', '') or key
except Exception:
    billing_key = os.environ.get('FAL_BILLING_KEY', '') or key

vertex_config = None
try:
    vertex_account = dict(st.secrets.get('vertex_service_account', {}))
    vertex_project = st.secrets.get('VERTEX_AI_PROJECT_ID', '') or vertex_account.get('project_id', '')
    if vertex_account and vertex_project:
        vertex_config = {'credentials': vertex_account, 'project': vertex_project}
except Exception:
    vertex_config = None


def setting(name):
    try:
        return st.secrets.get(name, '') or os.environ.get(name, '')
    except Exception:
        return os.environ.get(name, '')


# Langfuse traces every fal and Gemini call when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set.
tracing.configure(setting('LANGFUSE_PUBLIC_KEY'), setting('LANGFUSE_SECRET_KEY'), setting('LANGFUSE_BASE_URL'))
deployment = tracing.deployment_tag(setting('DEPLOYMENT_TAG'))
# Account and key tags, as in the SueMue VTO app.
trace_tags = (setting('GEMINI_ACCOUNT_TYPE') or 'free', setting('KEY_TYPE') or 'vertex_json')


def fal_cost_rows(run):
    """Billable units, price per unit, cost from units and the actual billed amount for a fal run."""
    units = run.get('fal_billable_units')
    price = run.get('fal_unit_price') or {}
    billing = run.get('billing') or {}
    billed = billing.get('cost_total')
    return [
        {'Item': 'Billable units', 'Value': str(units) if units is not None else 'Not returned'},
        {'Item': 'Price per unit (USD)',
         'Value': f"${price['unit_price']} per {price.get('unit') or 'unit'}" if price.get('unit_price') else 'Not available'},
        {'Item': 'Cost from units (USD)', 'Value': f"${run['fal_units_usd']}" if run.get('fal_units_usd') else 'Not available'},
        {'Item': 'Actual billed (USD)',
         'Value': f'${billed}' if billed is not None else 'Pending' if billing.get('status') == 'pending' else 'Not available'},
    ]


def output_filename(run):
    """Default download name for a generated image, with its file extension."""
    parts = [
        'vto', run['model'],
        run.get('product_name') or run.get('product_attributes', {}).get('product_name') or 'product',
        run.get('user_name') or 'user',
        run.get('resolution') or run['label'].split(' · ')[-1],
        run['request_id'],
    ]
    name = '-'.join(re.sub(r'[^a-zA-Z0-9._-]+', '-', str(part)).strip('._-') for part in parts)
    fmt = Image.open(io.BytesIO(run['image'])).format or 'PNG'
    return name + '.' + {'JPEG': 'jpg', 'WEBP': 'webp', 'PNG': 'png'}.get(fmt, 'png')

with st.sidebar:
    st.header('Model and settings')
    provider_choice = st.radio('Model provider', ['Gemini', 'fal'], horizontal=True)
    model_choices = ['Nano Banana 3'] if provider_choice == 'Gemini' else [name for name in MODELS if name != 'Nano Banana 3']
    model = st.selectbox('Model', model_choices)
    endpoint, kind, max_images = MODELS[model]
    st.caption(endpoint)
    tiers = ['1K', '2K']
    tier = st.selectbox('Resolution', tiers, index=tiers.index('2K'))
    options = {}
    if kind == 'vertex':
        options['thinking_level'] = 'minimal'
        st.caption('Vertex AI · minimal thinking')
        if not vertex_config:
            st.warning('The administrator must configure the Vertex service account in server secrets.')
    elif kind == 'gpt':
        options['quality'] = st.selectbox('Quality', ['low', 'medium'], index=1)
        options['reasoning_effort'] = st.selectbox('Reasoning effort', ['low', 'medium'], index=1)
        options['output_format'] = st.selectbox('Output format', ['png', 'jpeg', 'webp'])
    elif kind in ('flux31', 'flux3'):
        options['enable_prompt_expansion'] = False
        options['output_format'] = st.selectbox('Output format', ['png', 'jpeg'])
    elif kind == 'klein':
        options['enable_prompt_expansion'] = False
        options['output_format'] = st.selectbox('Output format', ['png', 'jpeg', 'webp'])
    elif kind == 'seedream':
        options['output_format'] = st.selectbox('Output format', ['png', 'jpeg'])
        options['watermark'] = False
    if kind == 'klein':
        use_seed = st.checkbox('Set seed')
        options['seed'] = int(st.number_input('Seed', min_value=0, value=42, step=1)) if use_seed else None
    if kind != 'vertex' and not key:
        st.warning(f'secrets.toml could not be read, so fal models are unavailable. {secrets_error}' if secrets_error else
                   'FAL_KEY was not found, so fal models are unavailable. Add it to secrets.toml '
                   'as a top-level line (above any [section]).')
    st.caption('Aspect ratio comes from the person image. FLUX 3/3.1 use fal auto aspect ratio.')
    previous_sessions = list_sessions()
    if previous_sessions:
        with st.expander(f'Previous sessions ({len(previous_sessions)})'):
            st.caption('Open earlier generations (kept for 12 hours) to view or compare them.')
            for saved in previous_sessions:
                when = datetime.fromtimestamp(saved['updated'], ZoneInfo('Asia/Kolkata')).strftime('%d %b %H:%M')
                st.markdown(f"**{when}** · {saved['runs']} run{'s' if saved['runs'] != 1 else ''}  \n"
                            f"{', '.join(saved.get('products', [])[:2]) or 'Product'} × "
                            f"{', '.join(saved.get('people', [])[:2]) or 'person'}  \n"
                            f"{', '.join(saved.get('models', [])[:3])}")
                if st.button('Open', key='open_session_' + saved['id']):
                    open_session(saved['id'])
                    st.rerun()

st.subheader('Person image')
person_mode = st.radio('Person source', ['Choose from catalog', 'Upload image'], horizontal=True)
person = None
if person_mode == 'Choose from catalog':
    users = user_images()
    selected_user = st.session_state.get('selected_user')
    for start in range(0, len(users), 8):
        columns = st.columns(8)
        for column, path in zip(columns, users[start:start + 8]):
            with column:
                show_catalog_preview(path)
                if st.button(path.stem, key='user_' + path.name, type='primary' if selected_user == path.name else 'secondary', use_container_width=True):
                    st.session_state.selected_user = path.name
                    record_activity(f'Selected person: {path.stem}')
                    st.rerun()
    if selected_user:
        selected_path = next((path for path in users if path.name == selected_user), None)
        if selected_path:
            person = selected_path.read_bytes()
            st.success(f'Selected person: {selected_path.stem}')
else:
    uploaded_person = st.file_uploader('Upload person image', type=['png', 'jpg', 'jpeg', 'webp'], key='person_upload')
    if uploaded_person:
        person = uploaded_person.getvalue()
        st.image(person, caption=uploaded_person.name, width=180)

st.subheader('Product')
product_mode = st.radio('Product source', ['Choose from catalog', 'Upload new product'], horizontal=True)
allowed_keys = ('front_1', 'back_1', 'side_1', 'top_closeup')
allowed_slots = [slot for slot in GARMENT_SLOTS if slot.key in allowed_keys]
slot_labels = {slot.key: slot.label for slot in allowed_slots}
slots = {}
slot_files = {}
product = {}
assignment_errors = []
if product_mode == 'Choose from catalog':
    products = load_catalog()
    selected_product = st.session_state.get('selected_product')
    for start in range(0, len(products), 6):
        columns = st.columns(6)
        for column, item in zip(columns, products[start:start + 6]):
            with column:
                show_catalog_preview(item['images']['front_1'])
                if st.button(item['name'], key='product_pick_' + item['name'], type='primary' if selected_product == item['name'] else 'secondary', use_container_width=True):
                    st.session_state.selected_product = item['name']
                    record_activity(f"Selected product: {item['name']}")
                    st.rerun()
    selected = next((item for item in products if item['name'] == selected_product), None)
    if selected:
        slots = {slot: path.read_bytes() for slot, path in selected['images'].items()}
        slot_files = {slot: path.name for slot, path in selected['images'].items()}
        st.success(f"Selected product: {selected['name']}")
        st.caption('Images sent: ' + ', '.join(slot_labels[key] for key in slots))
        with st.expander('Edit product attributes for this session', expanded=False):
            st.caption('These values are used for generation. The Excel workbook is never changed.')
            st.caption(f"SKU: {selected['row'].get('SKU') or '—'} · Number of components: {selected['row'].get('No. of Components') or '—'}")
            fields = [('product_name', 'Product name'), ('product_type', 'Product type'), ('fabric', 'Fabric'), ('embroidery', 'Embroidery'), ('craft', 'Craft'), ('fit', 'Fit'), ('components', 'Components')]
            product_id = hashlib.sha256(selected['name'].encode()).hexdigest()[:16]
            def reset_product_attributes():
                for field, _ in fields:
                    st.session_state[f'catalog_{product_id}_{field}'] = selected['attributes'].get(field, '')
            st.button('Reset attributes to Excel values', key='reset_product_' + product_id, on_click=reset_product_attributes)
            for field, label in fields:
                value = st.text_input(label, value=selected['attributes'].get(field, ''), key=f'catalog_{product_id}_{field}').strip()
                if value: product[field] = value
        with st.expander('Selected garment image previews'):
            cols = st.columns(4)
            for i, (slot, image) in enumerate(slots.items()):
                with cols[i]: show_catalog_preview(selected['images'][slot], caption=slot_labels[slot])
else:
    st.caption('Upload up to four garment photos together and assign each view. A front image is required.')
    uploads = st.file_uploader('Upload garment photos together', type=['png', 'jpg', 'jpeg', 'webp'], accept_multiple_files=True, key='garment_uploads')
    if len(uploads) > len(allowed_slots):
        assignment_errors.append('Upload no more than four garment photos.')
    for i, uploaded in enumerate(uploads[:len(allowed_slots)]):
        left, right = st.columns([1, 2])
        with left: st.image(uploaded, width=120, caption=uploaded.name)
        with right:
            chosen = st.selectbox('Garment view', allowed_keys, index=i, format_func=lambda key: slot_labels[key], key=f'garment_view_{i}')
        if chosen in slots:
            assignment_errors.append(f'Assign each photo a different view: {slot_labels[chosen]} is selected more than once.')
        else:
            slots[chosen] = uploaded.getvalue()
            slot_files[chosen] = uploaded.name
            if chosen == 'front_1':
                uploaded_product_name = Path(uploaded.name).stem
    slots = {slot.key: slots[slot.key] for slot in allowed_slots if slot.key in slots}
    with st.expander('Product details', expanded=False):
        fields = [('product_name', 'Product name'), ('product_type', 'Product type'), ('fabric', 'Fabric'), ('embroidery', 'Embroidery'), ('craft', 'Craft'), ('fit', 'Fit'), ('components', 'Components')]
        for field, label in fields:
            value = st.text_input(label, key='product_'+field).strip()
            if value: product[field] = value

components = list(dict.fromkeys(
    re.sub(r'^\d+\s+', '', part.strip())
    for part in product.get('components', '').split(',') if part.strip()
))
colour_change = False
changes = []
if components and (product_mode != 'Choose from catalog' or selected['attributes'].get('components')):
    with st.expander('Colour change', expanded=False):
        colour_change = st.checkbox('Change colour', key='change_colour_' + hashlib.sha256(product.get('product_name', '').encode()).hexdigest()[:12])
        if colour_change:
            for component in components:
                component_key = hashlib.sha256((product.get('product_name', '') + '|' + component).encode()).hexdigest()[:16]
                if st.checkbox(f'Change colour of {component}', key=f'recolour_{component_key}'):
                    colour = st.color_picker(f'Choose colour for {component}', value='#0F6E6E', key=f'colour_{component_key}')
                    changes.append((component, colour))

keys = list(slots)
errors = list(assignment_errors)
if not person: errors.append('Select or upload a person image.')
if 'front_1' not in slots: errors.append('Select a product or upload its front image.')
if 1 + len(keys) > max_images:
    errors.append(f'{model} accepts at most {max_images} images; the person image also counts.')
if colour_change and not changes:
    errors.append('Select at least one component to recolour.')
if not changes:
    changes = None

setting_text = ', '.join(f'{name}: {value}' for name, value in options.items() if value is not None)
track_selection('Model and settings', {'model': model, 'resolution': tier, 'settings': options},
                f'Model: {model} · {tier}' + (f' · {setting_text}' if setting_text else ''))
track_selection('Image sources', {'person': person_mode, 'product': product_mode},
                f'Sources: person {person_mode.lower()}, product {product_mode.lower()}')
if person_mode != 'Choose from catalog':
    track_selection('Uploaded person', {'name': uploaded_person.name, 'sha256': hashlib.sha256(person).hexdigest()} if uploaded_person else None,
                    f'Uploaded person: {uploaded_person.name}' if uploaded_person else None)
if product_mode != 'Choose from catalog':
    track_selection('Uploaded garments', [{'name': upload.name, 'sha256': hashlib.sha256(upload.getvalue()).hexdigest()} for upload in uploads],
                    'Uploaded garments: ' + ', '.join(upload.name for upload in uploads) if uploads else None)
track_selection('Garment views', keys, 'Garment views: ' + ', '.join(slot_labels[key] for key in keys) if keys else None)
attributes_key = 'Product attributes ' + (st.session_state.get('selected_product', '') if product_mode == 'Choose from catalog' else 'upload')
track_selection(attributes_key, product,
                'Product attributes edited' if attributes_key in st.session_state.get('activity_selections', {}) else None)
track_selection('Colour changes', changes,
                'Colour changes: ' + ', '.join(f'{component} → {colour}' for component, colour in changes) if changes else None)

# Reset only when prompt inputs change, not when switching models or rerunning.
prompt_context = json.dumps([keys, product, changes], sort_keys=True)
fingerprint = hashlib.sha256(prompt_context.encode()).hexdigest()
if st.session_state.get('prompt_fingerprint') != fingerprint:
    st.session_state.prompt_fingerprint = fingerprint
    st.session_state.edit_prompt = build_prompt(keys, changes, product)

with st.expander('View, edit, copy or download prompt before generation', expanded=False):
    st.text_area('Prompt sent to fal', key='edit_prompt', height=350, help='Edit here before generating. Use the text field to select and copy.')
    st.download_button('Download prompt', st.session_state.edit_prompt, file_name='vto-prompt.txt', mime='text/plain', on_click='ignore')
    def restore_prompt():
        st.session_state.edit_prompt = build_prompt(keys, changes, product)
    st.button('Restore original prompt', on_click=restore_prompt)

# Validate dimensions before submitting, without displaying price estimates.
if kind != 'vertex' and person and 'front_1' in slots and not assignment_errors:
    try:
        image_size(person, tier, kind)
    except (ValueError, OSError) as exc:
        errors.append(f'Output size: {exc}')

if errors:
    st.info(' '.join(errors))
session_id = st.session_state.session_id
active_job = jobs.current(session_id)
generating = bool(active_job and not active_job.done)
if st.button('Generate try-on', type='primary',
             disabled=generating or bool(errors) or (not vertex_config if kind == 'vertex' else not key)):
    # Capture every input now; the background job keeps running if settings change or the page reruns.
    person_name = (Path(st.session_state.get('selected_user', '')).stem if person_mode == 'Choose from catalog'
                   else Path(uploaded_person.name).stem)
    product_name = product.get('product_name') or (
        selected['name'] if product_mode == 'Choose from catalog' else uploaded_product_name)
    request = dict(
        model=model, garment_keys=keys, person=person, garments=[slots[k] for k in keys],
        prompt=st.session_state.edit_prompt, tier=tier, options=dict(options),
        label_number=len(st.session_state.runs) + 1,
        vertex_config=vertex_config if kind == 'vertex' else None,
    )
    person_file = st.session_state.get('selected_user') if person_mode == 'Choose from catalog' else uploaded_person.name
    trace_input = {
        'prompt': st.session_state.edit_prompt,
        'person_image': person_file,
        'garment_images': {slot_labels[k]: slot_files.get(k) for k in keys},
        'input_image_count': 1 + len(keys),
        'product_name': product_name, 'product_attributes': product.copy(), 'colour_changes': changes,
        'resolution': tier, 'settings': dict(options),
    }
    extras = {'user_name': person_name, 'product_name': product_name, 'resolution': tier,
              'garment_front': slots['front_1'], 'product_attributes': product.copy(), 'colour_changes': changes}

    def work(job, request=request, extras=extras, kind=kind, trace_input=trace_input, session_id=session_id):
        job.log({'event': 'selected_inputs', 'person': person_name, 'product': product_name,
                 'garment_slots': request['garment_keys'], 'colour_changes': extras['colour_changes']})
        endpoint = MODELS[request['model']][0]
        provider = 'Vertex AI' if kind == 'vertex' else 'fal'
        trace = tracing.start_generation(request['model'], endpoint, provider, request['tier'], deployment,
                                         trace_input, metadata={'model_name': request['model'], 'provider': provider},
                                         extra_tags=trace_tags)
        try:
            run = run_generation(**request, on_log=job.log)
        except Exception as exc:
            message = 'Vertex request failed' if kind == 'vertex' else str(exc).replace(key, '[redacted]') if key else str(exc)
            trace.finish(output={'status': 'failed'}, error=f'{type(exc).__name__}: {message}')
            raise
        run.update(extras)
        run['logs'] = list(job.entries)
        if kind != 'vertex':
            # USD right away from billable units × fal's list price; the billed amount follows later.
            run['fal_unit_price'] = fetch_unit_price(endpoint, key or billing_key)
            run['fal_units_usd'] = units_cost(run.get('fal_billable_units'), run['fal_unit_price'])
        # Saved right away so the result survives any rerun, refresh or session switch.
        store_run(session_id, run)
        finished_ns = time.time_ns()

        def check_billing():
            try:
                run['billing'] = fetch_request_billing(run['request_id'], billing_key, run['time_utc'])
            except Exception as exc:
                run['billing'] = {'status': 'unavailable', 'message': f'Billing not available: {type(exc).__name__}'}
            return run['billing'].get('status') != 'pending'

        def finish_trace():
            usage = tracing.run_usage(run)
            billing = run.get('billing') or {}
            trace.finish(
                output={'status': 'success', 'output_image': output_filename(run),
                        'output_size': f"{run['output_size'][0]}x{run['output_size'][1]}",
                        **({'fal_cost': {row['Item']: row['Value'] for row in fal_cost_rows(run)},
                            'cost_source': 'fal billing' if billing.get('cost_total') is not None
                            else 'billable units × list price' if run.get('fal_units_usd') else 'not available'}
                           if kind != 'vertex' else {})},
                usage=usage['usage'], cost=usage['cost'], end_time_ns=finished_ns,
                metadata={'model_name': request['model'], 'provider': provider, 'request_id': run['request_id'],
                          'upload_seconds': run['upload_seconds'], 'request_seconds': run['fal_request_seconds'],
                          'total_seconds': run['total_seconds'], 'billing_status': billing.get('status'),
                          'fal_billed_usd': billing.get('cost_total'), 'fal_billing_subtotal_usd': billing.get('cost_subtotal'),
                          'fal_billing_discount_usd': billing.get('cost_discount'),
                          'fal_billable_units': run.get('fal_billable_units'),
                          'fal_unit_price_usd': (run.get('fal_unit_price') or {}).get('unit_price'),
                          'fal_units_usd': run.get('fal_units_usd')})

        if kind == 'vertex' or check_billing():
            finish_trace()
            return run

        def wait_for_billing(job, session_id=session_id):
            # fal often posts the charge shortly after the result; keep checking for up to ~2 minutes.
            for _ in range(12):
                time.sleep(10)
                if check_billing():
                    break
            else:
                run['billing']['message'] = 'fal had not posted this charge after 2 minutes; check the fal dashboard.'
            store_run(session_id, run)
            finish_trace()
        job.after = wait_for_billing
        return run

    record_activity(f"Generating try-on: {person_name} × {product_name or 'product'} with {model} ({tier})…")
    jobs.start(session_id, f'{model} ({tier})', work).kind = kind
    st.session_state.job_error = None
    st.rerun()


def generation_status():
    """Poll the background job, stream its progress into the live log, and collect the result."""
    job = jobs.current(st.session_state.session_id)
    if not job:
        return
    input_count = len(job.entries[0]['garment_slots']) + 1 if job.entries else 0
    entries = list(job.entries)
    for entry in entries[job.shown:]:
        message = progress_message(entry, input_count)
        if message:
            record_activity(message)
    job.shown = len(entries)
    if not job.done:
        st.info(f'Generating with {job.description}… You can change settings meanwhile; this run keeps going.')
        return
    jobs.clear(st.session_state.session_id)
    if job.error:
        exc = job.error
        record_activity(f'Generation failed: {type(exc).__name__}')
        message = ('Vertex request failed. Check server logs and service-account configuration.' if job.kind == 'vertex'
                   else str(exc).replace(key, '[redacted]') if key else str(exc))
        st.session_state.job_error = f'Generation failed. {type(exc).__name__}: {message}'
    else:
        run = job.run
        if all(item.get('request_id') != run['request_id'] for item in st.session_state.runs):
            st.session_state.runs.insert(0, run)
        save_runs()
        record_activity(f"Image generated: {run['label']} · {run['output_size'][0]}×{run['output_size'][1]} in {run['total_seconds']}s")
        st.session_state.job_error = None
    st.rerun()


# Always mounted so the status box clears itself once the run is collected; polls only while a job exists.
st.fragment(run_every=2 if active_job else None)(generation_status)()
if st.session_state.get('job_error'):
    st.error(st.session_state.job_error)

def result_preview(data):
    """Bound display size without changing downloadable image bytes."""
    with Image.open(io.BytesIO(data)) as source:
        preview = ImageOps.exif_transpose(source).convert('RGB')
        preview.thumbnail((480, 360), Image.Resampling.LANCZOS)
        return preview


@st.fragment
def render_results():
    st.divider()
    st.subheader('Generations')
    if not st.session_state.runs:
        st.caption('Your generated images appear here during this browser session.')
    visible_runs = st.session_state.runs[:1]
    if len(st.session_state.runs) > 1:
        with st.expander(f"Older generation history ({len(st.session_state.runs) - 1})", expanded=False):
            st.caption('Older runs remain available in the comparison selector.')
            show_history = st.checkbox(
                'Show older generation results',
                key=f"show_history_{st.session_state.runs[0]['request_id']}")
            if show_history:
                visible_runs = st.session_state.runs
    for i, run in enumerate(visible_runs):
        with st.container(border=True):
            st.markdown(f"**{run['label']}**")
            left, right = st.columns([1, 1])
            with left:
                image_viewer([(run['model'], run['image'])], filename=f"vto-{run['request_id']}.png")
                default_name = output_filename(run).rsplit('.', 1)[0]
                def remember_name(run=run):
                    # The renamed file is also used as this run's label in side-by-side comparison.
                    run['display_name'] = st.session_state[f'name_{run["request_id"]}'].strip()
                    save_runs()
                name = st.text_input('Download filename', value=run.get('display_name') or default_name,
                                     key=f'name_{run["request_id"]}', on_change=remember_name)
                safe_name = re.sub(r'[^a-zA-Z0-9._-]+', '_', name).strip('._') or 'vto'
                fmt = Image.open(io.BytesIO(run['image'])).format or 'PNG'
                ext = {'JPEG': 'jpg', 'WEBP': 'webp', 'PNG': 'png'}.get(fmt, 'png')
                if not safe_name.lower().endswith('.'+ext): safe_name += '.'+ext
                st.download_button('Download image', run['image'], file_name=safe_name, mime=Image.MIME.get(fmt, 'application/octet-stream'), key=f'dl_{run["request_id"]}', on_click='ignore')
            with right:
                st.write(f"Model: **{run['model']}** · {run['view']} · {run['input_count']} input images")
                st.write(f"Total: **{run['total_seconds']} s** · Upload: {run['upload_seconds']} s · {'Vertex' if run.get('provider') == 'Vertex AI' else 'fal'} request: {run['fal_request_seconds']} s")
                st.markdown('**Cost and token breakdown**')
                st.table(cost_rows(run))
                if run.get('provider') == 'Vertex AI':
                    st.caption('Gemini costs are calculated from reported token usage and configured rates; they are not invoice charges.')
                else:
                    billing = run.get('billing', {})
                    if billing.get('cost_total') is not None:
                        st.caption('Total is the actual fal billing-event charge. Input/output costs appear only when explicitly returned in USD.')
                    else:
                        st.caption(billing.get('message', 'Actual billing is not available yet.'))
                if run.get('provider') != 'Vertex AI':
                    with st.expander('fal response · tokens, usage and cost', expanded=True):
                        st.table(fal_cost_rows(run))
                        counts = run.get('token_counts') or token_counts(run.get('provider_response', {}))
                        for field, title in [('input_tokens', 'Input tokens'), ('output_tokens', 'Output tokens'), ('total_tokens', 'Total tokens')]:
                            value = counts.get(field)
                            st.write(f"{title}: **{value}**" if value is not None else f'{title}: not returned')
                        st.caption('Cost from units = billable units (fal response header) × fal list price per unit. '
                                   'Actual billed is the charge from fal billing; it can take a minute or two to appear.')
                        returned = usage_fields(run.get('provider_response', {}))
                        if returned:
                            st.json(returned)
                            st.caption('Values returned by the model, with original field names. These are separate from the billing-event charge.')
                        else:
                            st.caption('This model returned no token, usage or cost fields. Actual charges are shown in Run details and tokens when billing is available.')
                        if run.get('queue_metrics'):
                            st.write('fal queue metrics')
                            st.json(run['queue_metrics'])
                    with st.expander('Full fal response'):
                        st.json(run.get('provider_response', {}))
                with st.expander('Run logs'):
                    input_count = run.get('input_count', 0)
                    lines = [progress_message(entry, input_count) for entry in run.get('logs', [])]
                    lines = [line for line in lines if line]
                    lines.append(f"Image generated: {run['output_size'][0]}×{run['output_size'][1]} in {run['total_seconds']}s")
                    st.code('\n'.join(lines), language=None)
                with st.expander('Run details and tokens'):
                    details = {k:v for k,v in run.items() if k not in ('image','person','prompt','garment_front','estimated_usd')}
                    st.json(details)
                    if run['usage'] is None: st.caption('Token usage was not included in the result usage field; check provider metadata and queue metrics above.')
                with st.expander('Prompt sent'):
                    st.code(run['prompt'], language=None)
                    st.download_button('Download this prompt', run['prompt'], file_name=f'prompt-{run["request_id"][:8]}.txt', key=f'prompt_{run["request_id"]}', on_click='ignore')
            if i == 0:
                st.markdown('**Compare side by side**')
                comparison_runs = {r['request_id']: r for r in st.session_state.runs}
                choices = ['original'] + (['garment_front'] if run.get('garment_front') else []) + list(comparison_runs)
                def comparison_label(choice):
                    if choice == 'original':
                        return 'Original person'
                    if choice == 'garment_front':
                        return 'Garment front · ' + run.get('product_name', 'Product')
                    item = comparison_runs[choice]
                    if item.get('display_name'):
                        return item['display_name']
                    return f"{item['label']} · {item.get('product_name', 'Product')} · {item.get('user_name', 'User')} · {choice[:8]}"
                def remember_comparison(run=run):
                    # Saved with the run so the chosen comparison survives a page refresh.
                    run['comparison_selection'] = st.session_state[f"side_by_side_{run['request_id']}"]
                    save_runs()
                saved_selection = [c for c in run.get('comparison_selection') or [] if c in choices]
                selected_comparisons = st.multiselect(
                    'Images to compare', choices,
                    default=saved_selection if 'comparison_selection' in run else
                    [c for c in ('original', 'garment_front', run['request_id']) if c in choices],
                    format_func=comparison_label,
                    key=f"side_by_side_{run['request_id']}", on_change=remember_comparison)
                if not selected_comparisons:
                    st.caption('Select images above to compare.')
                if selected_comparisons:
                    comparison_items = []
                    for choice in selected_comparisons:
                        data = (run['person'] if choice == 'original' else
                                run['garment_front'] if choice == 'garment_front' else
                                comparison_runs[choice]['image'])
                        comparison_items.append((comparison_label(choice), data))
                    image_viewer(comparison_items, height='content',
                                 filename=f"comparison-{run['request_id']}.png")



render_results()


# Refresh the live log while a background generation is running.
st.fragment(run_every=2 if generating else None)(render_live_log)()
