import os

# ==================================
# LOAD ENVIRONMENT VARIABLES
# ==================================
def load_env_file():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip("'").strip('"')
                os.environ[key] = value

load_env_file()

from fastapi import FastAPI, HTTPException, Form, File, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel 

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Boolean,
    ForeignKey
)
from public import router as public_router
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
# ==================================
# DATABASE CONFIGURATION
# ==================================
DATABASE_URL = "sqlite:///./employees.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

# ==================================
# EMPLOYEE MODEL
# ==================================
class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String, nullable=False)

    department = Column(String, nullable=False)

    age = Column(Integer, nullable=False)

    technology = Column(String, nullable=False)

    total_experience = Column(Integer, nullable=False)

    background_verification = Column(
        Boolean,
        default=False
    )

    manager_id = Column(
        Integer,
        ForeignKey("employees.id"),
        nullable=True
    )

    manager = relationship(
        "Employee",
        remote_side=[id],
        backref="team"
    )

# ==================================
# CREATE TABLES
# ==================================
Base.metadata.create_all(bind=engine)

# ==================================
# PYDANTIC SCHEMA
# ==================================
class EmployeeCreate(BaseModel):
    name: str
    department: str
    age: int
    technology: str
    total_experience: int
    background_verification: bool = False
    manager_id: int | None = None


def employee_to_dict(emp: Employee):
    return {
        "id": emp.id,
        "name": emp.name,
        "department": emp.department,
        "age": emp.age,
        "technology": emp.technology,
        "total_experience": emp.total_experience,
        "background_verification": emp.background_verification,
        "manager_id": emp.manager_id,
    }


def create_table(headers, rows):
    lines = [" | ".join(headers), " | ".join(["---"] * len(headers))]
    for row in rows:
        lines.append(" | ".join(str(item) for item in row))
    return "\n".join(lines)


def create_html_table(headers, rows):
    html_rows = [
        "<tr>" + "".join(f"<td>{item}</td>" for item in row) + "</tr>"
        for row in rows
    ]
    return "".join(html_rows)


# ==================================
# APP
# ==================================
app = FastAPI(
    title="Employee Manager & RAG System"
)

app.include_router(public_router)

from fastapi.staticfiles import StaticFiles
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

@app.get("/")
def root():
    return {"message": "RAG API Running"}

# ==================================
# CREATE MANAGER
# ==================================
@app.post("/managers/")
def create_manager(emp: EmployeeCreate):

    db = SessionLocal()

    manager = Employee(
        name=emp.name,
        department=emp.department,
        age=emp.age,
        technology=emp.technology,
        total_experience=emp.total_experience,
        background_verification=emp.background_verification,
        manager_id=None
    )

    db.add(manager)
    db.commit()
    db.refresh(manager)

    manager_id = manager.id

    db.close()

    # Trigger email notification to samalaharishkumar99@gmail.com
    try:
        from rag import send_smtp_email
        subject = f"New Manager Created: {manager.name}"
        body = (
            f"A new manager profile has been created.\n\n"
            f"Details:\n"
            f"- ID: {manager.id}\n"
            f"- Name: {manager.name}\n"
            f"- Department: {manager.department}\n"
            f"- Technology: {manager.technology}\n"
            f"- Experience: {manager.total_experience} years\n"
        )
        send_smtp_email("samalaharishkumar99@gmail.com", subject, body)
    except Exception as e:
        print(f"Failed to send creation email: {e}")

    return {
        "message": "Manager created successfully",
        "manager_id": manager_id
    }

# ==================================
# CREATE EMPLOYEE
# ==================================
@app.post("/employees/")
def create_employee(emp: EmployeeCreate):

    db = SessionLocal()

    if emp.manager_id:

        manager = db.query(Employee).filter(
            Employee.id == emp.manager_id
        ).first()

        if not manager:
            db.close()
            raise HTTPException(
                status_code=404,
                detail="Manager not found"
            )

    employee = Employee(
        name=emp.name,
        department=emp.department,
        age=emp.age,
        technology=emp.technology,
        total_experience=emp.total_experience,
        background_verification=emp.background_verification,
        manager_id=emp.manager_id
    )

    db.add(employee)
    db.commit()
    db.refresh(employee)

    employee_id = employee.id

    db.close()

    # Trigger email notification to samalaharishkumar99@gmail.com
    try:
        from rag import send_smtp_email
        subject = f"New Employee Created: {employee.name}"
        body = (
            f"A new employee profile has been created.\n\n"
            f"Details:\n"
            f"- ID: {employee.id}\n"
            f"- Name: {employee.name}\n"
            f"- Department: {employee.department}\n"
            f"- Technology: {employee.technology}\n"
            f"- Experience: {employee.total_experience} years\n"
        )
        send_smtp_email("samalaharishkumar99@gmail.com", subject, body)
    except Exception as e:
        print(f"Failed to send creation email: {e}")

    return {
        "message": "Employee created successfully",
        "employee_id": employee_id
    }

# ==================================
# EMPLOYEE TABLE
# ==================================
@app.get("/employees/")
def get_employees(format: str = "json"):

    db = SessionLocal()

    employees = db.query(Employee).filter(
        Employee.manager_id.isnot(None)
    ).all()

    db.close()

    if format.lower() == "table":
        headers = ["ID", "Name", "Department", "Total Experience", "Manager ID"]
        rows = [
            [
                emp.id,
                emp.name,
                emp.department,
                emp.total_experience,
                emp.manager_id if emp.manager_id else "-"
            ]
            for emp in employees
        ]
        return PlainTextResponse(content=create_table(headers, rows))

    return {
        "employees": [employee_to_dict(emp) for emp in employees],
        "table_link": "/employees/?format=table"
    }


@app.get("/employees/page", response_class=HTMLResponse)
def employees_page():
    return """
    <html>
      <head><title>Employees</title></head>
      <body>
        <h1>Employees</h1>
        <p>Click below to view employees in table format:</p>
        <a href='/employees/table'>View Employees Table</a>
      </body>
    </html>
    """


@app.get("/employees/table", response_class=HTMLResponse)
def employees_table():
    db = SessionLocal()

    employees = db.query(Employee).filter(
        Employee.manager_id.isnot(None)
    ).all()

    db.close()

    headers = ["ID", "Name", "Department", "Total Experience", "Manager ID"]
    rows = [
        [
            emp.id,
            emp.name,
            emp.department,
            emp.total_experience,
            emp.manager_id if emp.manager_id else "-"
        ]
        for emp in employees
    ]

    return f"""
    <html>
      <head><title>Employees Table</title></head>
      <body>
        <h1>Employees Table</h1>
        <table border='1' cellpadding='6' cellspacing='0'>
          <thead>
            <tr>{''.join(f'<th>{header}</th>' for header in headers)}</tr>
          </thead>
          <tbody>
            {create_html_table(headers, rows)}
          </tbody>
        </table>
        <p><a href='/employees/page'>Back to Employees Page</a></p>
      </body>
    </html>
    """


# ==================================
# MANAGER TABLE
# ==================================
@app.get("/managers/list")
def get_managers(format: str = "json"):

    db = SessionLocal()

    managers = db.query(Employee).filter(
        Employee.manager_id.is_(None)
    ).all()

    db.close()

    if format.lower() == "table":
        headers = ["ID", "Name", "Department", "Total Experience"]
        rows = [
            [
                manager.id,
                manager.name,
                manager.department,
                manager.total_experience
            ]
            for manager in managers
        ]
        return PlainTextResponse(content=create_table(headers, rows))

    return [employee_to_dict(manager) for manager in managers]

# ==================================
# GET SUBORDINATES RECURSIVELY
# ==================================
def get_subordinates(db, manager_id):

    employees = []

    direct_reports = db.query(Employee).filter(
        Employee.manager_id == manager_id
    ).all()

    for emp in direct_reports:

        employees.append(emp)

        employees.extend(
            get_subordinates(db, emp.id)
        )

    return employees

# ==================================
# MANAGER REPORT
# ==================================
@app.get("/report/manager")
def manager_report(
    manager_id: int | None = None,
    manager_name: str | None = None,
    employee_id: int | None = None,
    employee_name: str | None = None,
    format: str = "json"
):

    db = SessionLocal()

    manager = None

    if manager_id:

        manager = db.query(Employee).filter(
            Employee.id == manager_id
        ).first()

    elif manager_name:

        manager = db.query(Employee).filter(
            Employee.name.ilike(manager_name)
        ).first()

    elif employee_id:

        employee = db.query(Employee).filter(
            Employee.id == employee_id
        ).first()

        if not employee:
            db.close()
            raise HTTPException(
                status_code=404,
                detail="Employee not found"
            )

        if employee.manager_id is None:

            db.close()

            return {"message": f"{employee.name} is a Manager"}

        manager = db.query(Employee).filter(
            Employee.id == employee.manager_id
        ).first()

    elif employee_name:

        employee = db.query(Employee).filter(
            Employee.name.ilike(employee_name)
        ).first()

        if not employee:
            db.close()
            raise HTTPException(
                status_code=404,
                detail="Employee not found"
            )

        if employee.manager_id is None:

            db.close()

            return {"message": f"{employee.name} is a Manager"}

        manager = db.query(Employee).filter(
            Employee.id == employee.manager_id
        ).first()

    else:

        db.close()

        raise HTTPException(
            status_code=400,
            detail="Provide manager_id, manager_name, employee_id or employee_name"
        )

    if not manager:

        db.close()

        raise HTTPException(
            status_code=404,
            detail="Manager not found"
        )

    employees = get_subordinates(
        db,
        manager.id
    )

    html = f"""
    <html>
    <body>

    <h2>Manager Report</h2>

    <p>
    <b>Manager ID:</b> {manager.id}
    <br>
    <b>Manager Name:</b> {manager.name}
    </p>

    <table border="1" cellpadding="10">

        <tr>
            <th>Employee ID</th>
            <th>Employee Name</th>
            <th>Manager ID</th>
            <th>Manager Name</th>
        </tr>
    """

    for emp in employees:

        html += f"""
        <tr>
            <td>{emp.id}</td>
            <td>{emp.name}</td>
            <td>{manager.id}</td>
            <td>{manager.name}</td>
        </tr>
        """

    db.close()

    if format.lower() == "table":
        headers = ["Employee ID", "Employee Name", "Manager ID", "Manager Name"]
        rows = [
            [
                emp.id,
                emp.name,
                manager.id,
                manager.name
            ]
            for emp in employees
        ]
        header_lines = [
            f"Manager ID: {manager.id}",
            f"Manager Name: {manager.name}",
            "",
            "Subordinate Report:"
        ]
        return PlainTextResponse(content="\n".join(header_lines + [create_table(headers, rows)]))

    query_params = []
    if manager_id is not None:
        query_params.append(f"manager_id={manager_id}")
    if manager_name is not None:
        query_params.append(f"manager_name={manager_name}")
    if employee_id is not None:
        query_params.append(f"employee_id={employee_id}")
    if employee_name is not None:
        query_params.append(f"employee_name={employee_name}")

    query_string = "&".join(query_params)
    table_link = f"/report/manager?{query_string}&format=table" if query_string else "/report/manager?format=table"
    page_link = f"/report/manager/page?{query_string}" if query_string else "/report/manager/page"

    return {
        "manager": employee_to_dict(manager),
        "subordinates": [employee_to_dict(emp) for emp in employees],
        "table_link": table_link,
        "page_link": page_link
    }


@app.get("/report/manager/page", response_class=HTMLResponse)
def manager_report_page(
    manager_id: int | None = None,
    manager_name: str | None = None,
    employee_id: int | None = None,
    employee_name: str | None = None
):
    db = SessionLocal()

    manager = None

    if manager_id:
        manager = db.query(Employee).filter(
            Employee.id == manager_id
        ).first()

    elif manager_name:
        manager = db.query(Employee).filter(
            Employee.name.ilike(manager_name)
        ).first()

    elif employee_id:
        employee = db.query(Employee).filter(
            Employee.id == employee_id
        ).first()

        if not employee:
            db.close()
            raise HTTPException(
                status_code=404,
                detail="Employee not found"
            )

        if employee.manager_id is None:
            db.close()
            return HTMLResponse(content=f"<html><body><p>{employee.name} is a Manager</p></body></html>")

        manager = db.query(Employee).filter(
            Employee.id == employee.manager_id
        ).first()

    elif employee_name:
        employee = db.query(Employee).filter(
            Employee.name.ilike(employee_name)
        ).first()

        if not employee:
            db.close()
            raise HTTPException(
                status_code=404,
                detail="Employee not found"
            )

        if employee.manager_id is None:
            db.close()
            return HTMLResponse(content=f"<html><body><p>{employee.name} is a Manager</p></body></html>")

        manager = db.query(Employee).filter(
            Employee.id == employee.manager_id
        ).first()

    else:
        db.close()
        raise HTTPException(
            status_code=400,
            detail="Provide manager_id, manager_name, employee_id or employee_name"
        )

    if not manager:
        db.close()
        raise HTTPException(
            status_code=404,
            detail="Manager not found"
        )

    employees = get_subordinates(
        db,
        manager.id
    )

    db.close()

    headers = ["Employee ID", "Employee Name", "Manager ID", "Manager Name"]
    rows = [
        [
            emp.id,
            emp.name,
            manager.id,
            manager.name
        ]
        for emp in employees
    ]

    return f"""
    <html>
      <head><title>Manager Report</title></head>
      <body>
        <h1>Manager Report</h1>
        <p><strong>Manager ID:</strong> {manager.id}<br>
           <strong>Manager Name:</strong> {manager.name}</p>
        <table border='1' cellpadding='6' cellspacing='0'>
          <thead>
            <tr>{''.join(f'<th>{header}</th>' for header in headers)}</tr>
          </thead>
          <tbody>
            {create_html_table(headers, rows)}
          </tbody>
        </table>
        <p><a href='/employees/page'>Back to Employees Page</a></p>
      </body>
    </html>
    """


# ==================================
# EMAIL TRIGGER ENDPOINT
# ==================================
from rag import send_smtp_email

@app.post("/send-email")
async def trigger_email(
    recipient: str | None = Form(None),
    subject: str = Form(...),
    body: str = Form(...),
    html_body: str | None = Form(None),
    file: UploadFile | None = File(None)
):
    """
    Directly trigger an email from the main application using the .env credentials.
    Defaults the recipient to samalaharishkumar99@gmail.com if not specified or empty.
    Supports optional file attachments via form-data.
    """
    target_recipient = recipient.strip() if (recipient and recipient.strip()) else "samalaharishkumar99@gmail.com"
    subject = subject.strip()
    body = body.strip()
    html_body = html_body.strip() if html_body else None

    if not subject or not body:
        raise HTTPException(
            status_code=400,
            detail="subject and body are required fields"
        )

    # Read attachment file if provided
    attachment_data = None
    attachment_name = None
    if file:
        attachment_data = await file.read()
        attachment_name = file.filename

    email_sent, email_message = send_smtp_email(
        target_recipient,
        subject,
        body,
        html_body,
        attachment_data,
        attachment_name
    )
    
    if not email_sent:
        raise HTTPException(
            status_code=500,
            detail=email_message
        )

    return {
        "status": "success",
        "message": email_message,
        "recipient": target_recipient
    }


# ==================================
# GENERATE EMPLOYEE REPORT
# ==================================
@app.post("/employees/{employee_id}/report")
def generate_employee_report(employee_id: int):
    """
    Generates a beautifully styled HTML report for the employee,
    saves it inside the uploads directory as an HTML file,
    and returns its information.
    """
    db = SessionLocal()
    try:
        # Fetch the employee
        employee = db.query(Employee).filter(Employee.id == employee_id).first()
        if not employee:
            raise HTTPException(
                status_code=404,
                detail=f"Employee with ID {employee_id} not found"
            )

        # Fetch their manager if applicable
        manager_name = "N/A (Is a Manager)"
        if employee.manager_id:
            manager = db.query(Employee).filter(Employee.id == employee.manager_id).first()
            if manager:
                manager_name = f"{manager.name} (ID: {manager.id})"

        # Generate HTML content
        from urllib.parse import quote_plus
        employee_name = str(employee.name)
        keywords = quote_plus(employee_name)
        linkedin_url = f"https://www.linkedin.com/search/results/people/?keywords={keywords}"
        bg_status = "VERIFIED" if employee.background_verification else "PENDING"
        bg_color = "#10b981" if employee.background_verification else "#fbbf24"

        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Employee Profile Report - {employee.name}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #0f172a;
            color: #f1f5f9;
            margin: 0;
            padding: 2rem;
            line-height: 1.6;
        }}
        .report-card {{
            max-width: 650px;
            margin: 0 auto;
            background: #1e293b;
            border: 1px solid rgba(255, 255, 255, 0.1);
            border-radius: 16px;
            padding: 2.5rem;
            box-shadow: 0 10px 25px -5px rgba(0,0,0,0.3);
        }}
        .header {{
            border-bottom: 2px solid rgba(255, 255, 255, 0.1);
            padding-bottom: 1.5rem;
            margin-bottom: 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .header h1 {{
            margin: 0;
            font-size: 1.85rem;
            font-weight: 700;
            color: #ffffff;
        }}
        .badge {{
            display: inline-block;
            padding: 0.35rem 0.75rem;
            border-radius: 9999px;
            font-size: 0.8rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            background: {bg_color};
            color: #0f172a;
        }}
        .section-title {{
            font-size: 1.1rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #3b82f6;
            margin-top: 1.5rem;
            margin-bottom: 0.75rem;
            font-weight: 600;
        }}
        .grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 1.5rem;
            margin-bottom: 1.5rem;
        }}
        .field {{
            background: rgba(255,255,255,0.02);
            border: 1px solid rgba(255,255,255,0.05);
            border-radius: 8px;
            padding: 0.75rem 1rem;
        }}
        .field-label {{
            font-size: 0.75rem;
            color: #94a3b8;
            text-transform: uppercase;
            font-weight: 500;
            margin-bottom: 0.25rem;
        }}
        .field-value {{
            font-size: 1.05rem;
            font-weight: 600;
            color: #ffffff;
        }}
        .footer {{
            margin-top: 2.5rem;
            border-top: 1px solid rgba(255, 255, 255, 0.1);
            padding-top: 1.5rem;
            font-size: 0.85rem;
            color: #64748b;
            text-align: center;
        }}
        .linkedin-link {{
            color: #3b82f6;
            text-decoration: none;
            font-weight: 600;
        }}
        .linkedin-link:hover {{
            text-decoration: underline;
        }}
    </style>
</head>
<body>
    <div class="report-card">
        <div class="header">
            <div>
                <h1>Employee Profile Report</h1>
                <p style="margin: 0.25rem 0 0 0; color: #94a3b8; font-size: 0.95rem;">Sparkle HR System Record</p>
            </div>
            <span class="badge">{bg_status}</span>
        </div>

        <div class="section-title">General Information</div>
        <div class="grid">
            <div class="field">
                <div class="field-label">Employee Name</div>
                <div class="field-value">{employee.name}</div>
            </div>
            <div class="field">
                <div class="field-label">Employee ID</div>
                <div class="field-value">#{employee.id}</div>
            </div>
            <div class="field">
                <div class="field-label">Department</div>
                <div class="field-value">{employee.department}</div>
            </div>
            <div class="field">
                <div class="field-label">Age</div>
                <div class="field-value">{employee.age} Years</div>
            </div>
        </div>

        <div class="section-title">Professional Profile</div>
        <div class="grid">
            <div class="field">
                <div class="field-label">Primary Technology</div>
                <div class="field-value">{employee.technology}</div>
            </div>
            <div class="field">
                <div class="field-label">Total Experience</div>
                <div class="field-value">{employee.total_experience} Years</div>
            </div>
            <div class="field" style="grid-column: span 2;">
                <div class="field-label">Assigned Manager</div>
                <div class="field-value">{manager_name}</div>
            </div>
        </div>

        <div class="section-title">Verification & Links</div>
        <div class="field" style="margin-bottom: 1.5rem;">
            <div class="field-label">LinkedIn Search Profile</div>
            <div class="field-value">
                <a href="{linkedin_url}" class="linkedin-link" target="_blank">Search LinkedIn for {employee.name}</a>
            </div>
        </div>

        <div class="footer">
            Generated automatically on profile matching. Confidential document.
        </div>
    </div>
</body>
</html>"""

        # Save to uploads directory
        upload_dir = "uploads"
        os.makedirs(upload_dir, exist_ok=True)
        safe_emp_name = "".join(c for c in employee_name if c.isalnum() or c in (" ", "_", "-")).strip().replace(" ", "_")
        filename = f"Report_Employee_{employee.id}_{safe_emp_name}.html"
        filepath = os.path.join(upload_dir, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(html_content)

        return {
            "status": "success",
            "message": "Employee report generated successfully",
            "filename": filename,
            "filepath": filepath,
            "employee_id": employee.id,
            "employee_name": employee.name
        }

    finally:
        db.close()


# ==================================
# DASHBOARD ENDPOINT
# ==================================
@app.get("/dashboard", response_class=HTMLResponse)
def get_dashboard():
    """
    Serves the premium single-page dashboard HTML.
    """
    dashboard_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")
    if not os.path.exists(dashboard_path):
        raise HTTPException(
            status_code=404,
            detail="dashboard.html file not found in directory"
        )
    with open(dashboard_path, "r", encoding="utf-8") as f:
        return f.read()


# ==================================
# AUTOMATED SSH PORT FORWARDING TUNNEL
# ==================================
import subprocess
import threading
import re
import time
import atexit

TUNNEL_URL = None

def run_ssh_tunnel():
    global TUNNEL_URL
    # Kill any existing ssh processes to prevent port conflict or duplicates
    try:
        subprocess.run(["taskkill", "/f", "/im", "ssh.exe"], capture_output=True, timeout=2)
    except Exception:
        pass

    # Try pinggy.io first
    print("[Tunnel] Attempting to start Pinggy tunnel...")
    pinggy_cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30", "-R", "80:127.0.0.1:8000", "a.pinggy.io"]
    proc = None
    try:
        proc = subprocess.Popen(pinggy_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        
        def monitor_pinggy(stdout_stream):
            global TUNNEL_URL
            if stdout_stream:
                try:
                    for line in iter(stdout_stream.readline, ''):
                        # Search for http/https URL in the stdout line
                        urls = re.findall(r'https?://[a-zA-Z0-9.-]+\.pinggy\.link', line)
                        if urls:
                            TUNNEL_URL = urls[0]
                            print(f"\n==========================================")
                            print(f"PUBLIC SHAREABLE LINK: {TUNNEL_URL}/dashboard")
                            print(f"==========================================\n")
                    stdout_stream.close()
                except Exception:
                    pass

        if proc and proc.stdout:
            threading.Thread(target=monitor_pinggy, args=(proc.stdout,), daemon=True).start()
        
        # Wait up to 10 seconds for a URL
        for _ in range(20):
            if TUNNEL_URL:
                break
            time.sleep(0.5)

    except Exception as e:
        print(f"[Tunnel] Pinggy start exception: {e}")

    if not TUNNEL_URL:
        # Fallback to localhost.run
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=1)
            except Exception:
                pass
        print("[Tunnel] Pinggy did not yield a URL. Attempting localhost.run...")
        lh_cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30", "-R", "80:127.0.0.1:8000", "nokey@localhost.run"]
        try:
            proc = subprocess.Popen(lh_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
            
            def monitor_lh(stdout_stream):
                global TUNNEL_URL
                if stdout_stream:
                    try:
                        for line in iter(stdout_stream.readline, ''):
                            urls = re.findall(r'https?://[a-zA-Z0-9.-]+\.localhost\.run', line)
                            if urls:
                                TUNNEL_URL = urls[0]
                                print(f"\n==========================================")
                                print(f"PUBLIC SHAREABLE LINK: {TUNNEL_URL}/dashboard")
                                print(f"==========================================\n")
                        stdout_stream.close()
                    except Exception:
                        pass
            
            if proc and proc.stdout:
                threading.Thread(target=monitor_lh, args=(proc.stdout,), daemon=True).start()
        except Exception as e:
            print(f"[Tunnel] Localhost.run start exception: {e}")

    # Register cleanup
    def cleanup():
        nonlocal proc
        if proc:
            try:
                proc.terminate()
            except Exception:
                pass
    atexit.register(cleanup)

# Start tunnel thread
threading.Thread(target=run_ssh_tunnel, daemon=True).start()


@app.get("/tunnel")
def get_tunnel_status():
    global TUNNEL_URL
    if TUNNEL_URL:
        return {
            "status": "active",
            "url": TUNNEL_URL,
            "dashboard_url": f"{TUNNEL_URL}/dashboard"
        }
    else:
        return {
            "status": "pending",
            "message": "Tunnel is being established. Please refresh in a moment."
        }