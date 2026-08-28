from datetime import datetime, timedelta, timezone
from io import BytesIO
import hashlib
import os
import re
from typing import Optional

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from pypdf import PdfReader
from docx import Document as DocxDocument
import psycopg

app = FastAPI(title="Northstar Knowledge API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

SECRET = "local-demo-secret-change-in-production"
pwd = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
users = {"demo@northstar.io": {"id": "usr_demo", "email": "demo@northstar.io", "name": "Jordan Lee", "password": pwd.hash("northstar")}}
documents = [
    {"id": "doc_1", "name": "Q4_Operating_Playbook.pdf", "type": "PDF", "size": "2.4 MB", "status": "Indexed", "chunks": 84, "updated": "Today, 9:42 AM", "color": "coral"},
    {"id": "doc_2", "name": "Customer_Support_Policy.docx", "type": "DOCX", "size": "860 KB", "status": "Indexed", "chunks": 31, "updated": "Yesterday", "color": "blue"},
    {"id": "doc_3", "name": "Security_Controls_2025.pdf", "type": "PDF", "size": "4.1 MB", "status": "Processing", "chunks": 0, "updated": "Aug 26, 2025", "color": "violet"},
]
tickets = [{"id": "SUP-1048", "title": "SLA exception for enterprise renewal", "priority": "High", "status": "Open", "created": "2 hours ago"}, {"id": "SUP-1047", "title": "Missing usage export for finance", "priority": "Medium", "status": "In progress", "created": "Yesterday"}]
indexed_content = {}
DATABASE_URL = os.getenv("DATABASE_URL", "")
STOP_WORDS = {"a", "an", "are", "do", "does", "have", "in", "is", "it", "me", "of", "the", "there", "what", "which", "you", "your"}

class Login(BaseModel):
    email: str
    password: str
class Question(BaseModel):
    question: str
    conversation_id: Optional[str] = None
class TicketIn(BaseModel):
    title: str
    description: str
    priority: str = "Medium"

def token_for(user_id: str):
    return jwt.encode({"sub": user_id, "exp": datetime.now(timezone.utc) + timedelta(hours=8)}, SECRET, algorithm="HS256")
def current_user(authorization: Optional[str]):
    if not authorization: return users["demo@northstar.io"]
    try: return users["demo@northstar.io"] if jwt.decode(authorization.replace("Bearer ", ""), SECRET, algorithms=["HS256"]).get("sub") else None
    except JWTError: raise HTTPException(401, "Invalid token")

def relevant_terms(value: str):
    return {term for term in re.findall(r"\w+", value.lower()) if term not in STOP_WORDS and len(term) > 2}

def resume_projects(text: str):
    match = re.search(r"(?is)(?:projects?|academic projects?|personal projects?)\s*[:\-]?\s*(.*?)(?=\n\s*(?:education|experience|skills|certifications?|achievements?|internships?)\b|$)", text)
    if not match:
        return ""
    section = re.sub(r"\s+", " ", match.group(1)).strip(" -:")
    return section[:900]

def resume_project_titles(text: str):
    match = re.search(r"(?is)(?:projects?|academic projects?|personal projects?)\s*[:\-]?\s*(.*?)(?=\n\s*(?:education|experience|skills|certifications?|achievements?|internships?)\b|$)", text)
    if not match:
        return []
    section = match.group(1)
    titles = re.findall(r"(?m)^\s*([^|\n•]+?)\s*\|", section)
    return list(dict.fromkeys(title.strip(" -:") for title in titles if len(title.strip()) > 3))

def relevant_document_content(question: str, text: str):
    paragraphs = [re.sub(r"\s+", " ", part).strip() for part in re.split(r"\n|(?<=[.!?])\s+", text) if part.strip()]
    terms = relevant_terms(question)
    ranked = sorted(paragraphs, key=lambda paragraph: len(terms & relevant_terms(paragraph)), reverse=True)
    matches = [paragraph for paragraph in ranked if terms & relevant_terms(paragraph)]
    return (matches or paragraphs)[:5]

@app.get("/health")
async def health():
    database = {"configured": bool(DATABASE_URL), "connected": False}
    if DATABASE_URL:
        try:
            connection = await psycopg.AsyncConnection.connect(DATABASE_URL.replace("+asyncpg", ""), connect_timeout=2)
            await connection.execute("SELECT 1")
            await connection.close()
            database["connected"] = True
        except Exception as error:
            database["error"] = str(error).splitlines()[0]
    return {"status": "ok", "mode": "demo", "azure_configured": bool(os.getenv("AZURE_OPENAI_API_KEY")), "database": database, "indexed_documents": len(indexed_content)}
@app.post("/api/auth/login")
def login(payload: Login):
    user = users.get(payload.email)
    if not user or not pwd.verify(payload.password, user["password"]): raise HTTPException(401, "Use demo@northstar.io / northstar")
    return {"access_token": token_for(user["id"]), "user": {"id": user["id"], "email": user["email"], "name": user["name"]}}
@app.get("/api/me")
def me(authorization: Optional[str] = Header(None)): return current_user(authorization)
@app.get("/api/documents")
def list_documents(authorization: Optional[str] = Header(None)): current_user(authorization); return documents
@app.post("/api/documents/upload")
async def upload_document(file: UploadFile = File(...), authorization: Optional[str] = Header(None)):
    current_user(authorization)
    content = await file.read()
    extension = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else "txt"
    if extension == "pdf":
        text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages)
    elif extension == "docx":
        text = "\n".join(paragraph.text for paragraph in DocxDocument(BytesIO(content)).paragraphs)
    else:
        text = content.decode("utf-8", errors="ignore")
    words = re.findall(r"\w+", text)
    document_id = hashlib.md5(content).hexdigest()[:8]
    indexed_content[document_id] = {"name": file.filename, "text": text, "has_text": bool(text.strip())}
    item = {"id": document_id, "name": file.filename, "type": extension.upper(), "size": f"{max(1, len(content)//1024)} KB", "status": "Indexed", "chunks": max(1, len(words) // 120), "updated": "Just now", "color": "green"}
    documents.insert(0, item)
    return item
@app.post("/api/ask")
def ask(payload: Question, authorization: Optional[str] = Header(None)):
    current_user(authorization)
    q = payload.question.lower()
    if ("resume" in q or "cv" in q) and any(term in q for term in ("what", "which", "show", "see", "have")):
        resume_names = [document["name"] for document in indexed_content.values() if document["name"].lower().endswith((".pdf", ".docx", ".txt"))]
        if resume_names:
            names = ", ".join(dict.fromkeys(resume_names))
            return {"answer": f"I can see this uploaded resume document: {names}", "sources": [{"name": name, "page": 1, "score": 0.99} for name in dict.fromkeys(resume_names)], "conversation_id": payload.conversation_id or "conv_demo", "ticket": None}
        return {"answer": "I do not see an uploaded resume yet. Upload a PDF, DOCX, or TXT resume to search it.", "sources": [], "conversation_id": payload.conversation_id or "conv_demo", "ticket": None}
    if any(term in q for term in ("project", "title", "name")) and any(term in q for term in ("only", "what", "which", "there")):
        for document in indexed_content.values():
            titles = resume_project_titles(document["text"])
            if titles:
                return {"answer": "\n".join(titles), "sources": [{"name": document["name"], "page": 1, "score": 0.99}], "conversation_id": payload.conversation_id or "conv_demo", "ticket": None}
    created_ticket = None
    matching_documents = []
    for document in indexed_content.values():
        document_terms = relevant_terms(f"{document['name']} {document['text']}")
        question_terms = relevant_terms(q)
        if question_terms & document_terms:
            matching_documents.append(document)
    if matching_documents:
        document = matching_documents[0]
        if document["has_text"]:
            projects = resume_project_titles(document["text"]) if "project" in q else []
            if projects:
                answer = "\n".join(projects)
            else:
                passages = relevant_document_content(payload.question, document["text"])
                answer = f"From {document['name']}:\n" + "\n".join(f"- {passage}" for passage in passages) if passages else f"I found {document['name']}, but its extracted text does not contain enough detail to answer that question."
        else:
            answer = f"Yes. I found {document['name']} in your knowledge base. This PDF appears to be scanned, so no text could be extracted; OCR is needed to read its certificate details."
    elif "create" in q and "ticket" in q:
        created_ticket = {"id": f"SUP-{1049+len(tickets)}", "title": "AI assistant follow-up", "priority": "Medium", "status": "Open", "created": "Just now"}
        tickets.insert(0, created_ticket)
        answer = f"I created {created_ticket['id']} and assigned it a Medium priority. It is now open for the support team."
    elif "ticket" in q or "support" in q: answer = "I found a support workflow in the Customer Support Policy. I can create a ticket from this conversation once you confirm the title and priority."
    elif "sla" in q or "renewal" in q: answer = "The Q4 Operating Playbook recommends escalating enterprise renewal exceptions to the account owner within one business day, with a documented reason and customer impact."
    elif "security" in q: answer = "Security Controls 2025 is still being indexed. I can answer from the available sections now, or you can try again when processing completes."
    else: answer = "Based on the indexed enterprise documents, the recommended next step is to document the decision, assign an owner, and link the supporting customer or operational context."
    sources = [{"name": document["name"], "page": 1, "score": 0.98}] if matching_documents else [{"name": "Q4_Operating_Playbook.pdf", "page": 12, "score": 0.91}, {"name": "Customer_Support_Policy.docx", "page": 4, "score": 0.84}]
    return {"answer": answer, "sources": sources, "conversation_id": payload.conversation_id or "conv_demo", "ticket": created_ticket}
@app.get("/api/tickets")
def list_tickets(authorization: Optional[str] = Header(None)): current_user(authorization); return tickets
@app.post("/api/tickets")
def create_ticket(payload: TicketIn, authorization: Optional[str] = Header(None)):
    current_user(authorization); ticket = {"id": f"SUP-{1049+len(tickets)}", "title": payload.title, "priority": payload.priority, "status": "Open", "created": "Just now"}; tickets.insert(0, ticket); return ticket
