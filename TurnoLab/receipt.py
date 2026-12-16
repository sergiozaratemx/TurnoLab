from datetime import date
from textwrap import wrap


MONTHS = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()


def receipt_pdf(booking):
    day = date.fromisoformat(booking['day'])
    hour = booking['hour']
    end = int(hour[:2])*60 + int(hour[3:]) + booking['duration']
    times = f'{hour} a {end//60:02}:{end%60:02}'
    code = f"TL-{booking['id']:04}"
    operations = [b'0.08 g 0 641 612 151 re f']

    def text(x, y, size, value, bold=False, white=False):
        escaped = value.encode('cp1252', errors='replace').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')
        ink = '1' if white else '0.08'
        font = 'F2' if bold else 'F1'
        operations.append(f'{ink} g BT /{font} {size} Tf {x} {y} Td ('.encode() + escaped + b') Tj ET')

    text(54, 733, 15, 'TurnoLab', bold=True, white=True)
    text(54, 688, 31, 'Comprobante de reserva', bold=True, white=True)
    text(54, 594, 13, 'Folio', bold=True)
    text(210, 594, 16, code, bold=True)
    for y, label, value in [
        (556, 'Titular', booking['name']), (520, 'Espacio', booking['lab']),
        (484, 'Fecha', f'{day.day} de {MONTHS[day.month - 1]} de {day.year}'), (448, 'Horario', times),
        (412, 'Dirección', booking.get('address') or 'Consulta la ubicación con el responsable.'),
    ]:
        text(54, y, 13, label, bold=True)
        # El nombre puede ocupar dos líneas para respetar el margen del comprobante.
        words = value.split()
        line = ''
        line_y = y
        for word in words:
            while len(word) > 52:
                if line:
                    text(210, line_y, 12, line)
                    line_y -= 14
                    line = ''
                text(210, line_y, 12, word[:52])
                word = word[52:]
                line_y -= 14
            if len(line) + len(word) + 1 > 52:
                text(210, line_y, 12, line)
                line_y -= 14
                line = ''
            line = f'{line} {word}'.strip()
        if line:
            text(210, line_y, 12, line)
    text(54, 365, 12, f"{booking['service']}  /  {booking['duration']} min  /  MXN ${booking['price']/100:,.2f}", bold=True)
    text(54, 335, 19, 'Instrucciones del turno', bold=True)
    for y, line in [
        (310, '1. Llega al espacio indicado diez minutos antes del inicio.'),
        (285, '2. Presenta este folio al llegar.'),
        (260, '3. Si no puedes asistir, cancela el turno desde Mis reservas.'),
    ]:
        text(54, y, 13, line)
    if booking.get('instructions'):
        text(54, 215, 13, 'Indicaciones del espacio', bold=True)
        for index, line in enumerate(wrap(booking['instructions'], width=82)):
            text(54, 195 - index * 16, 12, line)
    if booking.get('doctor'):
        text(54, 121, 12, 'Profesional: '+booking['doctor'], bold=True)
    text(54, 73, 11, 'Consulta el estado actualizado de la reserva en TurnoLab.')
    stream = b'\n'.join(operations)
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R /Lang (es-MX) >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
        f'<< /Length {len(stream)} >>\nstream\n'.encode() + stream + b'\nendstream',
    ]
    result = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = []
    for index, value in enumerate(objects, start=1):
        offsets.append(len(result))
        result.extend(f'{index} 0 obj\n'.encode() + value + b'\nendobj\n')
    xref = len(result)
    result.extend(f'xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n'.encode())
    for offset in offsets:
        result.extend(f'{offset:010d} 00000 n \n'.encode())
    result.extend(f'trailer\n<< /Size {len(offsets) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(result)
