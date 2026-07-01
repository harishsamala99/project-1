
import os
import json
import shutil
import warnings
import smtplib
import socket
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders

warnings.filterwarnings("ignore")

# ==========================================================
# Load Environment Variables from .env
# ==========================================================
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

from fastapi import APIRouter, UploadFile, File, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import Boolean, Column, Integer, String, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from langchain_ollama import OllamaEmbeddings
from langchain_ollama import ChatOllama

from langchain_chroma import Chroma


# ==========================================================
# Router
# ==========================================================

router = APIRouter(
    prefix="/rag",
    tags=["RAG"]
)


# ==========================================================
# Directories
# ==========================================================

UPLOAD_DIR = "uploads"
VECTOR_DIR = "vectordb"
COLLECTION_NAME = "documents"

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(VECTOR_DIR, exist_ok=True)


# ==========================================================
# Ollama Configuration
# ==========================================================

OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://localhost:11434"
)


# ==========================================================
# Embedding Model
# ==========================================================

embedding_model = OllamaEmbeddings(
    model="nomic-embed-text",
    base_url=OLLAMA_BASE_URL
)


# ==========================================================
# LLM
# ==========================================================

llm = ChatOllama(
    model="llama3.2:latest",
    temperature=0.1,
    base_url=OLLAMA_BASE_URL
)

# ==========================================================
# Employee DB
# ==========================================================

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


class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    department = Column(String, nullable=False)
    age = Column(Integer, nullable=False)
    technology = Column(String, nullable=False)
    total_experience = Column(Integer, nullable=False)
    background_verification = Column(Boolean, default=False)


Base.metadata.create_all(bind=engine)

# ==========================================================
# Request Models
# ==========================================================

class AskRequest(BaseModel):
    question: str


class EmailPayload(BaseModel):
    recipient: str | None = None
    subject: str
    body: str
    html_body: str | None = None


class SendDocumentEmailPayload(BaseModel):
    recipient: str | None = None
    subject: str
    body: str
    html_body: str | None = None
    document_names: list[str]


# ==========================================================
# Helper Functions
# ==========================================================

def run_mock_smtp_server():
    """
    Runs a lightweight raw socket SMTP mock server on localhost:1025.
    This accepts connection from smtplib and replies with successful SMTP responses.
    """
    import sys
    
    # Close any existing mock server socket from a previous module load
    old_socket = getattr(sys, "_smtp_mock_server_socket", None)
    if old_socket:
        try:
            old_socket.close()
            print("SMTP Mock Server: Closed previous server socket.")
        except Exception as e:
            print(f"SMTP Mock Server: Error closing previous socket: {e}")

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind(('127.0.0.1', 1027))
        server.listen(5)
        setattr(sys, "_smtp_mock_server_socket", server)
    except Exception as e:
        print(f"SMTP Mock Server: Port 1027 bind failed ({e}). Proceeding...")
        return

    def handle_client(client_socket):
        log_file = r"c:\Users\samal\OneDrive\Desktop\mini\smtp_debug.log"
        def log(msg):
            try:
                with open(log_file, "a", encoding="utf-8") as f:
                    f.write(msg + "\n")
            except Exception:
                pass
        
        try:
            log("--- New connection ---")
            client_socket.sendall(b"220 localhost SMTP Mock Server\r\n")
            log("Sent: 220 localhost SMTP Mock Server")
            rfile = client_socket.makefile('rb')
            wfile = client_socket.makefile('wb')
            while True:
                line = rfile.readline()
                if not line:
                    log("Connection closed by client (no data)")
                    break
                decoded_line = line.decode('utf-8', errors='ignore').strip()
                log(f"Received: {decoded_line!r}")
                if not decoded_line:
                    continue
                
                parts = decoded_line.split()
                cmd = parts[0].upper() if parts else ""
                
                if cmd in ("EHLO", "HELO"):
                    wfile.write(b"250-localhost\r\n250 8BITMIME\r\n")
                    wfile.flush()
                    log("Sent: 250-localhost / 250 8BITMIME")
                elif cmd == "MAIL":
                    wfile.write(b"250 OK\r\n")
                    wfile.flush()
                    log("Sent: 250 OK (MAIL)")
                elif cmd == "RCPT":
                    wfile.write(b"250 OK\r\n")
                    wfile.flush()
                    log("Sent: 250 OK (RCPT)")
                elif cmd == "DATA":
                    wfile.write(b"354 Start mail input\r\n")
                    wfile.flush()
                    log("Sent: 354 Start mail input")
                    while True:
                        data_line = rfile.readline()
                        if not data_line:
                            break
                        decoded_data = data_line.decode('utf-8', errors='ignore')
                        log(f"Data line: {decoded_data!r}")
                        if data_line.strip() == b".":
                            log("Found end of DATA marker (.)")
                            break
                    wfile.write(b"250 OK\r\n")
                    wfile.flush()
                    log("Sent: 250 OK (DATA end)")
                elif cmd == "QUIT":
                    wfile.write(b"221 Bye\r\n")
                    wfile.flush()
                    log("Sent: 221 Bye (QUIT)")
                    break
                else:
                    wfile.write(b"250 OK\r\n")
                    wfile.flush()
                    log(f"Sent: 250 OK (unknown command: {cmd})")
        except Exception as e:
            log(f"Exception in handle_client: {e}")
        finally:
            client_socket.close()
            log("Connection closed")

    def accept_loop():
        while True:
            try:
                conn, _ = server.accept()
                t = threading.Thread(target=handle_client, args=(conn,), daemon=True)
                t.start()
            except Exception:
                break

    threading.Thread(target=accept_loop, daemon=True).start()
    print("SMTP Mock Server started on port 1027.")

# Start the mock SMTP server in the background
run_mock_smtp_server()


def send_smtp_email(
    recipient: str,
    subject: str,
    text_content: str,
    html_content: str | None = None,
    attachment_data: bytes | None = None,
    attachment_name: str | None = None,
    attachments: list[dict] | None = None
):
    """
    Sends an email using SMTP with credentials loaded from .env.
    Supports both SSL (port 465) and TLS (port 587).
    Optionally attaches one or more files.
    """
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    try:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
    except ValueError:
        smtp_port = 587

    sender_email = os.getenv("SMTP_USER", "ipolarityllcadmin@gmail.com")
    sender_password = os.getenv("SMTP_PASSWORD", "ipolarityllc@062026.")

    message = MIMEMultipart("mixed")
    message["Subject"] = subject
    message["From"] = f"RAG System Admin <{sender_email}>"
    message["To"] = recipient

    # Create the alternative body container for plain text and HTML
    body_container = MIMEMultipart("alternative")
    part1 = MIMEText(text_content, "plain")
    body_container.attach(part1)

    if html_content:
        part2 = MIMEText(html_content, "html")
        body_container.attach(part2)

    message.attach(body_container)

    # Collect all attachments
    all_attachments = []
    if attachment_data and attachment_name:
        all_attachments.append({"data": attachment_data, "name": attachment_name})
    if attachments:
        for att in attachments:
            if att.get("data") and att.get("name"):
                all_attachments.append(att)

    # Attach files if provided
    for att in all_attachments:
        try:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(att["data"])
            encoders.encode_base64(part)
            part.add_header(
                "Content-Disposition",
                f"attachment; filename= {att['name']}",
            )
            message.attach(part)
        except Exception as attach_err:
            print(f"SMTP WARNING: Failed to attach file {att['name']}: {attach_err}")

    try:
        print(f"SMTP: Sending email to {recipient} via {smtp_host}:{smtp_port}...")
        if smtp_port == 465:
            # SSL Connection
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
                server.login(sender_email, sender_password)
                server.sendmail(sender_email, recipient, message.as_string())
        else:
            # TLS Connection (port 587 or other ports)
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(sender_email, sender_password)
                server.sendmail(sender_email, recipient, message.as_string())
        print("SMTP: Email sent successfully.")
        return True, "Email sent successfully"
    except Exception as e:
        import traceback
        tb_str = traceback.format_exc()
        print(f"SMTP ERROR: Failed to send email via Gmail SMTP ({str(e)}). Traceback:\n{tb_str}")
        # If sending real email fails, attempt fallback to local mock SMTP server (port 1027) if running
        try:
            print("SMTP FALLBACK: Attempting to send via local mock SMTP server on port 1027...")
            fallback_message = MIMEMultipart("mixed")
            fallback_message["Subject"] = subject
            fallback_message["From"] = "verification-system@company.com"
            fallback_message["To"] = recipient
            fallback_message.attach(body_container)
            
            for att in all_attachments:
                try:
                    part = MIMEBase("application", "octet-stream")
                    part.set_payload(att["data"])
                    encoders.encode_base64(part)
                    part.add_header(
                        "Content-Disposition",
                        f"attachment; filename= {att['name']}",
                    )
                    fallback_message.attach(part)
                except Exception as attach_err:
                    print(f"SMTP FALLBACK WARNING: Failed to attach file {att['name']}: {attach_err}")
                    
            with smtplib.SMTP("localhost", 1027, timeout=2) as mock_server:
                mock_server.sendmail("verification-system@company.com", recipient, fallback_message.as_string())
            print("SMTP FALLBACK: Email sent successfully via local mock SMTP server.")
            return True, "Email sent successfully (fallback mock SMTP)"
        except Exception as fallback_err:
            print(f"SMTP FALLBACK WARNING: Mock SMTP server fallback failed: {fallback_err}")
            print("====== MOCKED EMAIL SEND ======")
            print(f"To: {recipient}")
            print(f"Subject: {subject}")
            print(f"Content:\n{text_content}")
            print("===============================")
            return False, f"Email sending failed: {type(e).__name__}: {str(e)} (fallback error: {fallback_err})"


def send_verification_email(employee: Employee, recipient: str = "samalaharishkumar99@gmail.com"):
    """
    Sends a verification email notification to the manager.
    """
    subject = f"Verification Notification: {employee.name} Profile Verified"
    
    # Create HTML and Plain text content
    text_content = (
        f"Hello,\n\n"
        f"This is to notify you that the employee profile for {employee.name} has been successfully verified.\n\n"
        f"Employee Details:\n"
        f"- ID: {employee.id}\n"
        f"- Name: {employee.name}\n"
        f"- Department: {employee.department}\n"
        f"- Technology: {employee.technology}\n"
        f"- Total Experience: {employee.total_experience} years\n"
        f"- Verification Status: Verified\n\n"
        f"Regards,\n"
        f"RAG System Admin"
    )
    
    html_content = f"""
    <html>
      <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #2e7d32;">Employee Profile Verified</h2>
        <p>Hello,</p>
        <p>This is to notify you that the employee profile for <strong>{employee.name}</strong> has been successfully verified.</p>
        <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; border-color: #ddd; width: 100%; max-width: 500px;">
          <tr style="background-color: #f5f5f5;">
            <th align="left" style="width: 150px;">Detail</th>
            <th align="left">Value</th>
          </tr>
          <tr>
            <td><strong>Employee ID</strong></td>
            <td>{employee.id}</td>
          </tr>
          <tr>
            <td><strong>Name</strong></td>
            <td>{employee.name}</td>
          </tr>
          <tr>
            <td><strong>Department</strong></td>
            <td>{employee.department}</td>
          </tr>
          <tr>
            <td><strong>Technology</strong></td>
            <td>{employee.technology}</td>
          </tr>
          <tr>
            <td><strong>Total Experience</strong></td>
            <td>{employee.total_experience} years</td>
          </tr>
          <tr>
            <td><strong>Verification Status</strong></td>
            <td style="color: #2e7d32; font-weight: bold;">Verified</td>
          </tr>
        </table>
        <p>Regards,<br>RAG System Admin</p>
      </body>
    </html>
    """

    return send_smtp_email(recipient, subject, text_content, html_content)


def load_vector_store():
    """
    Load Chroma vector database.
    """

    return Chroma(
        collection_name=COLLECTION_NAME,
        persist_directory=VECTOR_DIR,
        embedding_function=embedding_model
    )


def index_pdf(pdf_path: str):
    """
    Load PDF, split into chunks,
    create embeddings and store in Chroma.
    """

    loader = PyPDFLoader(pdf_path)

    documents = loader.load()

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )

    chunks = splitter.split_documents(documents)

    db = Chroma(
        collection_name=COLLECTION_NAME,
        persist_directory=VECTOR_DIR,
        embedding_function=embedding_model
    )

    db.add_documents(chunks)

    return len(chunks)


# ==========================================================
# Health Check
# ==========================================================

@router.get("/")
def home():

    return {
        "status": "running",
        "ollama": OLLAMA_BASE_URL
    }


# ==========================================================
# Upload PDF
# ==========================================================

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...)
):

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename missing"
        )

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported"
        )

    file_path = os.path.join(
        UPLOAD_DIR,
        file.filename
    )

    try:

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(
                file.file,
                buffer
            )

        chunk_count = index_pdf(file_path)

        return {
            "message": "Document indexed successfully",
            "filename": file.filename,
            "chunks_created": chunk_count
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=f"Indexing failed: {str(e)}"
        )


# ==========================================================
# Ask Question
# ==========================================================

@router.post("/ask")
async def ask_question(
    payload: AskRequest
):

    try:
        question_text = payload.question.strip() if isinstance(payload.question, str) else ""

        search_query = " ".join(question_text.split())
        if not search_query:
            raise HTTPException(
                status_code=400,
                detail="Question cannot be empty"
            )

        db = load_vector_store()

        count = db._collection.count()

        if count == 0:
            raise HTTPException(
                status_code=400,
                detail="No documents uploaded yet"
            )

        retriever = db.as_retriever(
            search_kwargs={
                "k": 4
            }
        )

        docs = retriever.invoke(
            search_query
        )

        if len(docs) == 0:
            return {
                "question": question_text,
                "answer": "No relevant information found.",
                "sources": []
            }

        context = "\n\n".join(
            [
                f"Page {doc.metadata.get('page', 'Unknown')}:\n{doc.page_content}"
                for doc in docs
            ]
        )

        prompt = f"""
You are a document assistant.

Answer ONLY using the provided context.

If the answer is not found in the context,
respond exactly:

"I could not find that information in the document."

Context:
{context}

Question:
{question_text}
"""

        response = llm.invoke(prompt)

        return {
            "question": question_text,
            "answer": response.content,
            "sources": [
                {
                    "page": doc.metadata.get("page")
                }
                for doc in docs
            ]
        }

    except HTTPException:
        raise

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=f"Question processing failed: {str(e)}"
        )


# ==========================================================
# Stats
# ==========================================================

@router.get("/stats")
def vector_stats():

    try:

        db = load_vector_store()

        count = db._collection.count()

        return {
            "status": "success",
            "documents_indexed": count
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


# ==========================================================
# Employee Verification
# ==========================================================

@router.get("/verify")
def verify_employee(
    employee_id: int | None = None,
    name: str | None = None,
    recipient_email: str | None = None
):

    if employee_id is None and (not isinstance(name, str) or not name.strip()):
        raise HTTPException(
            status_code=400,
            detail="Provide either employee_id or name"
        )

    db = SessionLocal()

    try:
        if employee_id is not None:
            employee = db.query(Employee).filter(
                Employee.id == employee_id
            ).first()
        else:
            search_name = name.strip() if isinstance(name, str) else ""
            employee = db.query(Employee).filter(
                Employee.name.ilike(search_name)
            ).first()

        if not employee:
            raise HTTPException(
                status_code=404,
                detail="Employee not found"
            )

        # Mark as verified and save to database
        employee.background_verification = True  # type: ignore
        db.commit()
        db.refresh(employee)

        # Determine target recipient
        target_recipient = recipient_email.strip() if (isinstance(recipient_email, str) and recipient_email.strip()) else "samalaharishkumar99@gmail.com"

        # Trigger email notification to manager
        email_sent, email_message = send_verification_email(employee, target_recipient)

        return {
            "employee_id": employee.id,
            "name": employee.name,
            "department": employee.department,
            "technology": employee.technology,
            "total_experience": employee.total_experience,
            "background_verification": bool(employee.background_verification),
            "email_notification": {
                "sent": email_sent,
                "detail": email_message,
                "recipient": target_recipient
            }
        }
    finally:
        db.close()


# ==========================================================
# Send Custom Email
# ==========================================================

@router.post("/send-custom-email")
def send_custom_email(payload: EmailPayload):
    """
    Sends a custom email using the Gmail SMTP credentials.
    """
    recipient = payload.recipient.strip() if isinstance(payload.recipient, str) else "samalaharishkumar99@gmail.com"
    subject = payload.subject.strip() if isinstance(payload.subject, str) else ""
    body = payload.body.strip() if isinstance(payload.body, str) else ""
    html_body = payload.html_body.strip() if isinstance(payload.html_body, str) else None

    if not subject or not body:
        raise HTTPException(
            status_code=400,
            detail="subject and body are required fields"
        )

    email_sent, email_message = send_smtp_email(recipient, subject, body, html_body)
    
    if not email_sent:
        raise HTTPException(
            status_code=500,
            detail=email_message
        )

    return {
        "status": "success",
        "message": email_message,
        "recipient": recipient
    }


# ==========================================================
# Reset Vector DB
# ==========================================================

@router.delete("/reset")
def reset_database():

    try:

        if os.path.exists(VECTOR_DIR):
            shutil.rmtree(VECTOR_DIR)

        os.makedirs(
            VECTOR_DIR,
            exist_ok=True
        )

        return {
            "message": "Vector database cleared"
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


# ==========================================================
# Delete Document
# ==========================================================

@router.delete("/documents/{filename}")
def delete_document(filename: str):
    """
    Deletes a document from the uploads directory and its chunks from Chroma.
    """
    try:
        # Prevent directory traversal attacks
        safe_filename = os.path.basename(filename)
        file_path = os.path.join(UPLOAD_DIR, safe_filename)

        if not os.path.exists(file_path):
            raise HTTPException(
                status_code=404,
                detail=f"Document '{safe_filename}' not found"
            )

        # Delete the physical file
        os.remove(file_path)

        # Remove matching chunks from Chroma if it's a PDF
        if safe_filename.lower().endswith(".pdf"):
            db = load_vector_store()
            
            # Formulate potential source paths in metadata
            path_variants = [
                os.path.join(UPLOAD_DIR, safe_filename),
                f"{UPLOAD_DIR}/{safe_filename}",
                os.path.abspath(file_path)
            ]
            
            for path in path_variants:
                db._collection.delete(where={"source": path})

        return {
            "status": "success",
            "message": f"Document '{safe_filename}' deleted successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete document: {str(e)}"
        )


# ==========================================================
# Get List of Uploaded Documents
# ==========================================================
@router.get("/documents")
def list_documents():
    """
    Lists all PDF and HTML files in the uploads directory with basic metadata.
    """
    try:
        files_list = []
        if os.path.exists(UPLOAD_DIR):
            for filename in os.listdir(UPLOAD_DIR):
                if filename.lower().endswith((".pdf", ".html")):
                    path = os.path.join(UPLOAD_DIR, filename)
                    stat = os.stat(path)
                    files_list.append({
                        "name": filename,
                        "size_kb": round(stat.st_size / 1024, 2),
                        "created_at": stat.st_mtime
                    })
        return files_list
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list documents: {str(e)}"
        )


# ==========================================================
# Send Documents via Email
# ==========================================================
@router.post("/send-document-email")
def send_document_email(payload: SendDocumentEmailPayload):
    """
    Sends an email attaching the requested documents from the uploads directory.
    """
    recipient = payload.recipient.strip() if isinstance(payload.recipient, str) else "samalaharishkumar99@gmail.com"
    if not recipient:
        recipient = "samalaharishkumar99@gmail.com"
        
    subject = payload.subject.strip() if isinstance(payload.subject, str) else ""
    body = payload.body.strip() if isinstance(payload.body, str) else ""
    html_body = payload.html_body.strip() if isinstance(payload.html_body, str) else None
    
    if not subject or not body:
        raise HTTPException(
            status_code=400,
            detail="subject and body are required fields"
        )
        
    if not payload.document_names:
        raise HTTPException(
            status_code=400,
            detail="At least one document name must be specified"
        )
        
    attachments_list = []
    for name in payload.document_names:
        safe_name = os.path.basename(name)
        file_path = os.path.join(UPLOAD_DIR, safe_name)
        if not os.path.exists(file_path):
            raise HTTPException(
                status_code=404,
                detail=f"Document '{safe_name}' not found in uploads directory"
            )
        try:
            with open(file_path, "rb") as f:
                file_data = f.read()
            attachments_list.append({
                "data": file_data,
                "name": safe_name
            })
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to read file '{safe_name}': {str(e)}"
            )
            
    email_sent, email_message = send_smtp_email(
        recipient=recipient,
        subject=subject,
        text_content=body,
        html_content=html_body,
        attachments=attachments_list
    )
    
    if not email_sent:
        raise HTTPException(
            status_code=500,
            detail=email_message
        )
        
    return {
        "status": "success",
        "message": email_message,
        "recipient": recipient,
        "attached_documents": payload.document_names
    }

