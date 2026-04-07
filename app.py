import io
import os
import re
from flask import Flask, jsonify, render_template, request
from PIL import Image, ImageOps
import pytesseract

app = Flask(__name__)

BRANDS = [
    'RENAULT', 'PEUGEOT', 'CITROEN', 'MITSUBISHI', 'NISSAN', 'TOYOTA', 'KIA',
    'HYUNDAI', 'VOLKSWAGEN', 'SKODA', 'AUDI', 'BMW', 'MERCEDES', 'CHERY', 'HAVAL',
    'GEELY', 'LADA', 'VAZ', 'UAZ', 'FORD', 'HONDA', 'MAZDA', 'SUZUKI', 'LEXUS'
]

PLATE_PATTERNS = [
    re.compile(r'\b[ABEKMHOPCTYX]\d{3}[ABEKMHOPCTYX]{2}\d{2,3}\b', re.I),
    re.compile(r'\b\d{4}[ABEKMHOPCTYX]{2}\d{2,3}\b', re.I),
]
VIN_RE = re.compile(r'\b[A-HJ-NPR-Z0-9]{17}\b')
NAME_RE = re.compile(r'\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+\b')


def clean_text(text: str) -> str:
    text = text.replace('|', 'I').replace('О', 'O')
    return re.sub(r'\s+', ' ', text).strip()


def run_ocr_variants(image: Image.Image) -> str:
    variants = []
    gray = ImageOps.grayscale(image)
    variants.append(gray)
    variants.append(ImageOps.autocontrast(gray))
    variants.append(ImageOps.invert(ImageOps.autocontrast(gray)))

    texts = []
    config = '--oem 3 --psm 6'
    for img in variants:
        for lang in ('rus+eng', 'eng'):
            try:
                texts.append(pytesseract.image_to_string(img, lang=lang, config=config))
            except Exception:
                pass
    return '\n'.join(t for t in texts if t)


def extract_fields(text: str):
    text = clean_text(text)
    compact = re.sub(r'[^A-Za-zА-Яа-яЁё0-9]', ' ', text.upper())

    plate = None
    for pat in PLATE_PATTERNS:
        m = pat.search(compact)
        if m:
            plate = m.group(0)
            break

    vin = None
    vins = VIN_RE.findall(compact)
    if vins:
        vin = vins[0]

    fio = None
    # First try explicit 3-part Russian name on original text
    m = NAME_RE.search(text)
    if m:
        fio = m.group(0)
    else:
        # Basic fallback around owner keywords
        owner_match = re.search(r'(СОБСТВЕННИК|ВЛАДЕЛЕЦ|ФАМИЛИЯ|NAME)[:\s]+([А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?)', text, re.I)
        if owner_match:
            fio = owner_match.group(2)

    brand = None
    for b in BRANDS:
        if b in compact:
            brand = b.title()
            break

    return {
        'plate': plate or '',
        'vin': vin or '',
        'fio': fio or '',
        'brand': brand or '',
        'raw_text': text,
    }


@app.get('/')
def index():
    return render_template('index.html')


@app.get('/health')
def health():
    return {'ok': True}


@app.post('/api/recognize')
def recognize():
    if 'image' not in request.files:
        return jsonify({'error': 'Файл не получен'}), 400

    file = request.files['image']
    if not file.filename:
        return jsonify({'error': 'Пустой файл'}), 400

    try:
        image = Image.open(io.BytesIO(file.read())).convert('RGB')
    except Exception:
        return jsonify({'error': 'Не удалось открыть изображение'}), 400

    text = run_ocr_variants(image)
    result = extract_fields(text)
    return jsonify(result)


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 10000))
    app.run(host='0.0.0.0', port=port)
