from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from lifecare.money import money, balance

def receipt(invoice, items, payments, patient_name=""):
    buf = BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("LifeCare+ | Invoice &amp; payment statement", styles["Title"]),
             Paragraph(f"Invoice #{invoice['invoice_no']} | {escape(str(invoice['created_at']))}", styles["Normal"]),
             Paragraph(f"Patient: {escape(patient_name)}", styles["Normal"]), Spacer(1, 15)]
    data = [["Description", "Qty", "Unit (INR)", "Amount (INR)"]]
    for item in items:
        data.append([Paragraph(escape(item["description"]),styles["Normal"]),str(item["quantity"]),str(money(item["unit_price"])),str(money(item["amount"]))])
    t = Table(data, colWidths=[225,45,85,90], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#DCEFEA")),("GRID",(0,0),(-1,-1),0.25,colors.lightgrey),("VALIGN",(0,0),(-1,-1),"TOP")]))
    story.extend([t,Spacer(1,15),Paragraph(f"Total: INR {money(invoice['total'])}", styles["Normal"])])
    for payment in payments:
        story.append(Paragraph(f"Payment {escape(str(payment['created_at']))}: INR {money(payment['amount'])} ({escape(payment['method'])}) · {escape(payment['id'])}", styles["Normal"]))
    due = balance(invoice["total"],payments)
    story.append(Paragraph(f"Balance: INR {due} | {'PAID' if due==0 else 'PAYMENT DUE'}",styles["Heading2"]))
    SimpleDocTemplate(buf).build(story)
    return buf.getvalue()
