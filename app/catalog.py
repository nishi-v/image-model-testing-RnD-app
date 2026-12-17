"""Read the local VTO workbook and map its products to named image views."""
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

DATA = Path(__file__).resolve().parent.parent / 'Data'
NS = {'x': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
VIEWS = {'front_1': 'f1', 'back_1': 'b1', 'side_1': 's1', 'top_closeup': 'tc1'}
ATTRIBUTES = {'Product Name': 'product_name', 'Product Type': 'product_type', 'Fabric': 'fabric',
              'Embroidery': 'embroidery', 'Craft': 'craft', 'Fit': 'fit', 'Components': 'components'}


def _column(reference):
    result = 0
    for char in re.match(r'[A-Z]+', reference).group():
        result = result * 26 + ord(char) - ord('A') + 1
    return result - 1


def workbook_rows(path):
    """Read the first sheet's stored values, including Excel shared strings."""
    with ZipFile(path) as book:
        strings = []
        if 'xl/sharedStrings.xml' in book.namelist():
            root = ET.fromstring(book.read('xl/sharedStrings.xml'))
            strings = [''.join(t.text or '' for t in item.findall('.//x:t', NS)) for item in root.findall('x:si', NS)]
        root = ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
        rows = []
        for row in root.findall('.//x:sheetData/x:row', NS):
            cells = {}
            for cell in row.findall('x:c', NS):
                kind = cell.get('t')
                value = cell.find('x:v', NS)
                if kind == 'inlineStr':
                    text = ''.join(t.text or '' for t in cell.findall('.//x:t', NS))
                elif value is None:
                    text = ''
                elif kind == 's':
                    text = strings[int(value.text)]
                else:
                    text = value.text or ''
                cells[_column(cell.get('r'))] = text.strip()
            rows.append(cells)
    if not rows:
        return []
    headers = rows[0]
    return [{header: row.get(i, '') for i, header in headers.items() if header} for row in rows[1:]]


def load_catalog():
    base = DATA / 'Original Product Data'
    rows = workbook_rows(base / 'Attributes Data.xlsx')
    images = list((base / 'Product Images').iterdir())
    products = []
    for row in rows:
        name = row.get('Product Name', '').strip()
        if not name:
            continue
        found = {}
        for slot, suffix in VIEWS.items():
            matches = [p for p in images if p.is_file() and p.stem.casefold() == f'{name} {suffix}'.casefold() and p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'}]
            if matches:
                found[slot] = sorted(matches)[0]
        if 'front_1' in found:
            products.append({'name': name, 'images': found, 'row': row,
                             'attributes': {key: row.get(label, '') for label, key in ATTRIBUTES.items() if row.get(label, '')}})
    return products


def user_images():
    folder = DATA / 'User Images'
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}),
                  key=lambda p: int(re.search(r'\d+', p.stem).group()) if re.search(r'\d+', p.stem) else 10**9)
