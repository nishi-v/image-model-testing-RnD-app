# fal garment try-on tester

A Streamlit test UI for Vertex Nano Banana 3 and fal image-edit alternatives to the local React/Gemini VTO workflow. The prompt modules in `app/prompts/` are copied from `react_local_vto_garments`; they build the same women front-view garment slot, product detail, and colour-change prompts. The only helper added is a standard Python logger for the original prompt loader.

## Run locally

```bash
uv sync
```

Set the fal key on the **server**, not in the browser. Create `.streamlit/secrets.toml`:

```toml
FAL_KEY = "your-fal-api-key"
```

Alternatively set `FAL_KEY` as an environment variable. Never commit the key; `.streamlit/` and `.env` are ignored by git.

```bash
uv run streamlit run streamlit_app.py
```

For Streamlit Community Cloud, set `FAL_KEY` in the app's deployment secrets. For other hosts use their secret manager or server environment. Testers do not need the key and the app does not send it to their browsers. Access to the deployed app still permits generation using your account: restrict access through your hosting provider's authentication and spending controls.

## Vertex AI credentials for Nano Banana 3

Set `VERTEX_AI_PROJECT_ID` and a `[vertex_service_account]` table in `.streamlit/secrets.toml` or the hosting platform's Streamlit secrets. Copy the corresponding values from your Google Cloud service-account JSON, including all fields. The private key must use escaped `\n` characters inside the TOML string. Example structure (replace all placeholders):

```toml
FAL_KEY = "your-fal-key"
VERTEX_AI_PROJECT_ID = "your-project-id"

[vertex_service_account]
type = "service_account"
project_id = "your-project-id"
private_key_id = "your-key-id"
private_key = "-----BEGIN PRIVATE KEY-----\nYOUR-PRIVATE-KEY\n-----END PRIVATE KEY-----\n"
client_email = "your-service-account@your-project-id.iam.gserviceaccount.com"
client_id = "your-client-id"
auth_uri = "https://accounts.google.com/o/oauth2/auth"
token_uri = "https://oauth2.googleapis.com/token"
auth_provider_x509_cert_url = "https://www.googleapis.com/oauth2/v1/certs"
client_x509_cert_url = "your-certificate-url"
universe_domain = "googleapis.com"
```

The Vertex option sends the original prompt followed by the selected images directly to Vertex AI, uses the global endpoint, and fixes thinking level to minimal. It does not require a fal key. Your Google Cloud project must have Vertex AI enabled and the service account must have appropriate permissions. Vertex token usage is displayed if returned. Input, output and thinking costs use standard global list rates ($1.50 per million input tokens, $0.15 cached input, $30 image output and $7.50 text/thinking output). The total is only calculated when the necessary usage fields are present; estimates may differ from your billed charge. Never commit credentials.

## Usage

1. Choose a model and settings, then select a preview from the user and product catalogs, or switch either selection to upload a new image or product. Catalog products load their Excel attributes and available front, back, side and top-close-up photos automatically. Attributes can be edited for the current session and reset to the Excel values; the workbook is never modified. Uploaded products accept up to four photos and manual attributes. A front image is required. When components are present, the colour-change controls let you select pieces and colours.
2. Open the prompt section to inspect, edit, copy, or download the original prompt before generating. Prompt edits are reset if the garment slots or product details change. Model switching preserves the edit. GPT quality and reasoning effort choices are low and medium. Prompt expansion is fixed off for the FLUX endpoints.
3. Click Generate. Results and settings appear below; rename the download and use the comparison slider to compare with the person.

Every generation remains visible for the current Streamlit browser session. Session history is held in server memory and is lost when the session ends or the server restarts; download images and prompts to retain them. Results are not shared across sessions. For fal models, images are uploaded to fal and generated images are downloaded from its returned URL. Nano Banana 3 sends the images directly to Vertex AI.

The `Data/` directory must be included in deployment. The catalog reads the first worksheet of `Data/Original Product Data/Attributes Data.xlsx`; product image names follow `<Product Name> f1`, `b1`, `s1` and `tc1`. Other product photos are retained on disk but are not used by the catalog.

## Limits and reporting

- GPT accepts up to 16 input images; Seedream and FLUX accept 10. Remove garment photos if a request exceeds the selected model limit. The prompt is rebuilt with the exact images and numbering sent.
- The interface offers 1K and 2K only. GPT, Seedream and Klein use dimensions calculated from the person's aspect ratio; dimensions must be rounded for each API. FLUX 3/3.1 use the first reference's aspect ratio through `auto` and fal's resolution tier. The endpoints define their resolution tiers; 2K is not a universal 2048-pixel long-edge limit for FLUX. For Seedream, the minimum pixel count can prevent very narrow photos from satisfying both the minimum and the 2048-pixel long-edge cap; those requests are rejected before upload.
- FASHN is intentionally excluded: its dedicated try-on endpoint does not accept the original prompt or multiple garment references. All included models are prompt-based image editors.
- Upload, fal request and total wall time are measured locally. fal request time includes queueing, network and generation. Provider result metadata, queue metrics, timings, and token usage are shown when fal includes them. The documented GPT edit output schema does not guarantee token usage. Missing tokens are not zero. Prices are approximate in USD; the actual billed charge is not returned by these documented response schemas. GPT and Klein cost is shown as unavailable when it cannot be reliably calculated; Seedream and FLUX 3/3.1 use published pricing as of 2026-12-17.
- The current fal endpoints and schemas can change. Test with a small paid request after deployment before relying on billing or output comparisons.

## Project files

- `app/prompt_service.py` exposes the React VTO prompt builder; `app/prompts/` contains its copied prompt modules.
- `app/models/` contains separate fal request adapters and pricing estimates for GPT, Seedream, FLUX and FLUX Klein.
- `main.py` prepares images, uploads them, submits the selected fal request and collects the result and timing.
- `streamlit_app.py` is the user interface and deployment entry point.
- `app/vto_backend.py` contains shared output-size handling.
- `app/catalog.py` loads user images, workbook attributes, and matching product views.

## Actual fal billing

After each fal generation the app looks up billing events by its request ID and shows
the billed USD amount, subtotal, discount and units under **Run details and tokens**.
Use **Refresh billing** if the event is not available yet; this only refreshes the
results fragment and does not generate another image. Estimates stay separate.

Add a server-side top-level secret (before any TOML table headers):
```toml
FAL_BILLING_KEY = "your-billing-permission-key"
```
The app falls back to FAL_KEY when a separate billing key is absent. The key needs
the BILLING preset or billing:usage:read, auth:keys:read and account:users:read.
Missing permissions or delayed billing never discard a generated image.
Billing lookup does not apply to direct Vertex generations.
