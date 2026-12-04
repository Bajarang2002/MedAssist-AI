# MedAssist AI – Healthcare AI Assistant

MedAssist AI is a full-stack, AI-powered healthcare assistant built using Flask, LangChain, Google Gemini, Pinecone, and PostgreSQL. It uses Retrieval-Augmented Generation (RAG) to provide medical information based on indexed medical documents, with clinical safety guardrails and personalized consultation history.

## 🚀 Live Demo

**Deployed Application:** [https://medassist-ai-1-m09p.onrender.com](https://medassist-ai-1-m09p.onrender.com)

## Key Features

- **AI Medical Assistant:** RAG-based medical question answering using Google Gemini.
- **Medical Document Retrieval:** Pinecone vector database with HuggingFace embeddings.
- **Secure Authentication:** JWT-based login, registration, and password recovery.
- **Clinical Safety:** Emergency detection and medical response guardrails.
- **Document Analysis:** Upload PDF, TXT, MD, and CSV files for contextual analysis.
- **Consultation History:** User-specific conversations and saved medical notes.
- **PDF Reports:** Export consultation reports and generate doctor handoff summaries.
- **Health Tools:** BMI, BMR, TDEE, hydration calculator, and blood pressure reference.

## Tech Stack

| Category | Technologies |
|---|---|
| Backend | Python 3.11, Flask |
| AI / LLM | LangChain, Google Gemini |
| RAG / Vector Database | Pinecone |
| Embeddings | HuggingFace |
| Database | PostgreSQL |
| Authentication | JWT, Werkzeug |
| PDF Processing | PyMuPDF, PyPDF |
| Frontend | HTML, CSS, JavaScript, Jinja2 |
| Deployment | Docker, Gunicorn, AWS EC2, Render |

## Project Structure

```text
MedAssist-AI/
│
├── app.py
├── store_index.py
├── requirements.txt
├── Dockerfile
├── setup.py
├── .env.example
│
├── src/
│   ├── auth.py
│   ├── db.py
│   ├── helper.py
│   └── prompts.py
│
├── templates/
├── static/
├── Data/
└── research/
```

## Installation & Setup

### 1. Clone the repository

```bash
git clone <YOUR_REPOSITORY_URL>
cd MedAssist-AI
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate it:

**Windows:**
```bash
venv\Scripts\activate
```

**Linux:**
```bash
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file:

```env
GOOGLE_API_KEY=your_google_api_key
PINECONE_API_KEY=your_pinecone_api_key
HUGGINGFACEHUB_API_TOKEN=your_huggingface_token
DATABASE_URL=your_postgresql_connection_url
JWT_SECRET_KEY=your_secret_key
GEMINI_MODEL=gemini-3.1-flash-lite
PINECONE_INDEX_NAME=medical-chatbot
```

### 5. Prepare the Pinecone index

Add medical PDF documents to the `Data/` directory and run:

```bash
python store_index.py
```

### 6. Run the application

```bash
python app.py
```

Open your browser:

```text
http://localhost:5000
```

## Docker Deployment

Build the Docker image:

```bash
docker build -t medassist-ai .
```

Run the container:

```bash
docker run -p 8000:8000 --env-file .env medassist-ai
```

Open:

```text
http://localhost:8000
```

## Security & Medical Disclaimer

- Keep API keys and database credentials secure. Never commit `.env` files.
- MedAssist AI provides informational support only and is not a substitute for professional medical diagnosis, treatment, or emergency care.
- In an emergency, contact your local emergency services immediately.

## Author

**Bajarang Dhamanekar**

AI/ML Engineer | Python Developer
