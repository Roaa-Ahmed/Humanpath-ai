# HumanPath AI — المشروع كامل

الفولدر فيه جزئين:
- humanpath-ai  → الفرونت (React)
- humanpath-backend → الباك (FastAPI)

## 1) شغّل الباك الأول
افتح Terminal جوه فولدر humanpath-backend واكتب:

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python -m uvicorn app.main:app --port 8000

لما تشوف "Uvicorn running on http://127.0.0.1:8000" يبقى شغال.
جرّبه على: http://localhost:8000/docs

## 2) شغّل الفرونت في Terminal تاني
جوه فولدر humanpath-ai:

    npm install
    npm run dev

افتح اللينك اللي هيطلع (http://localhost:5173).

ملف .env موجود جاهز جوه humanpath-ai وفيه VITE_API_BASE=http://localhost:8000
فالفرونت هيكلم الباك الحقيقي على طول.

## ملاحظات
- لو الباك مقفول، الفرونت بيرجع للداتا الوهمية ومش بيقع.
- الاختبار بياخد حوالي 20 ثانية عشان الشاشة تتحرك.
- كل حاجة في الذاكرة، فلو قفلت الباك الاختبارات تتمسح.
