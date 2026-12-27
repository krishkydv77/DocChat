
from pathlib import Path
from docx import Document

def pdf(path, lines):   # chhota text PDF, bina extra library
    body = "BT /F1 11 Tf 50 780 Td 16 TL " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            f"<</Length {len(body)}>>stream\n{body}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += f"{i} 0 obj\n{o}\nendobj\n"
    x = len(out)
    out += "xref\n0 6\n0000000000 65535 f \n" + "".join(f"{o:010} 00000 n \n" for o in offs)
    Path(path).write_bytes((out + f"trailer\n<</Size 6/Root 1 0 R>>\nstartxref\n{x}\n%%EOF").encode())

for c in ("acme", "techno", "finserv"):
    Path(f"sample_docs/{c}").mkdir(parents=True, exist_ok=True)
d = Document()
d.add_heading("Acme Leave Policy", 0)
for line in ["Every employee gets 24 days of paid annual leave per year.", "Sick leave is 10 days per year.",
             "Maternity leave is 26 weeks.", "Unused annual leave up to 8 days can be carried forward.",
             "Leave must be requested 7 days in advance."]:
    d.add_paragraph(line)
d.save("sample_docs/acme/leave_policy.docx")
Path("sample_docs/acme/salary_structure_hr.csv").write_text(
    "grade,designation,annual_salary_inr\nG1,Associate,600000\nG2,Senior Associate,950000\nG3,Manager,1800000\n")
Path("sample_docs/acme/employee_guidelines.txt").write_text(
    "Office hours are 10 AM to 7 PM. Work from home is allowed 2 days per week. Laptops must be locked when unattended.\n")
pdf("sample_docs/techno/api_documentation.pdf", ["Techno API Documentation",
    "Authentication uses a Bearer API key in the Authorization header.",
    "Rate limit is 100 requests per minute per API key.", "Create a user with POST /v2/users.",
    "Error ERR_4012 means the API key has expired."])
Path("sample_docs/techno/dev_guidelines.txt").write_text(
    "Development guidelines: every pull request needs 2 approvals. Production deploys happen on Tuesday and Thursday.\n")
pdf("sample_docs/finserv/annual_report.pdf", ["FinServ Annual Report FY2026",
    "Total revenue was INR 480 crore, up 18 percent year on year.", "Net profit was INR 62 crore.",
    "The board recommends a dividend of INR 5 per share."])
Path("sample_docs/finserv/quarterly_performance.csv").write_text(
    "quarter,revenue_crore,profit_crore\nQ1,105,12\nQ2,115,14\nQ3,125,17\nQ4,135,19\n")
print("sample_docs ready")
