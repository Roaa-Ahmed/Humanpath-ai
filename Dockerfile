# ============================================================================
# HumanPath AI — خدمة واحدة: الفرونت (React) + الباك إند (FastAPI) + Chromium
# ملف واحد للنشر: بيبني الفرونت، بيسطّب Chromium، وبيشغّل uvicorn على بورت الهوست.
# ============================================================================

# ---------- 1) بناء الفرونت ----------
FROM node:20-slim AS frontend
WORKDIR /build
COPY humanpath-ai/package.json humanpath-ai/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY humanpath-ai/ ./
# التطبيق بيتقدّم من نفس السيرفر، فالطلبات بتروح على /api نسبي.
# الملف ده بياخد الأولوية على أي .env قديم فيه localhost.
RUN printf 'VITE_API_BASE=\n' > .env.production
# عميل الـ API لازم يعتبر نفسه "لايف" في البيلد النهائي (نفس الأصل، من غير VITE_API_BASE).
RUN grep -q 'export const isLive = API_BASE.length > 0' src/api/client.js \
 || (echo 'client.js changed upstream: update the sed line in this Dockerfile' && false)
RUN sed -i 's/export const isLive = API_BASE.length > 0/export const isLive = import.meta.env.PROD || API_BASE.length > 0/' src/api/client.js
RUN npm run build

# ---------- 2) الباك إند + Chromium ----------
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PORT=7860 \
    HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HUMANPATH_HEADLESS=1 \
    HUMANPATH_MAX_BROWSERS=1 \
    HUMANPATH_THINK_SCALE=0 \
    HUMANPATH_AGENT_TIMEOUT=180

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl tzdata fonts-liberation fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -m -u 1000 user

WORKDIR /home/user/app
COPY humanpath-backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# Chromium + كل مكتبات النظام اللي بيحتاجها، بتتحمّل مرة واحدة وقت البيلد.
# من غيرها الـ backend بيرجع للمحاكاة ويكتب السبب في التشغيل، فالصفحة ما تقعش.
RUN python -m playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

COPY --chown=user humanpath-backend/ ./
COPY --chown=user --from=frontend /build/dist ./app/static

# غلاف صغير بيقدّم الفرونت على / ويحدّ من ذاكرة Chromium (app/main.py مش بيتلمس)
RUN printf '%s\n' \
  '"""يقدّم الفرونت المتبني على / والـ API زي ما هو على /api (نفس الدومين).' \
  '' \
  'الملف ده الـ Dockerfile بيولّده وقت البيلد، عشان app/main.py يفضل زي ما الفريق سايبه.' \
  '"""' \
  'from pathlib import Path' \
  '' \
  'from fastapi.staticfiles import StaticFiles' \
  '' \
  '# ---------------------------------------------------------------- ذاكرة Chromium' \
  '# الخطة المجانية عندها 512MB رام. الأعلام دي بتقلّل استهلاك Chromium من غير ما' \
  '# توقف التصفح، ومهمة جوه الحاويات اللي /dev/shm بتاعها صغير.' \
  '_CHROMIUM_ARGS = [' \
  '    "--disable-dev-shm-usage",' \
  '    "--disable-gpu",' \
  '    "--disable-software-rasterizer",' \
  '    "--renderer-process-limit=1",' \
  '    "--js-flags=--max-old-space-size=192",' \
  '    "--disable-features=Translate,BackForwardCache,AcceptCHFrame,MediaRouter",' \
  '    "--no-first-run",' \
  '    "--no-default-browser-check",' \
  ']' \
  '' \
  '' \
  'def _limit_chromium_memory() -> None:' \
  '    """بيزوّد الأعلام دي على أي تشغيل لـ Chromium. لو Playwright مش موجود بنكمل عادي."""' \
  '    try:' \
  '        from playwright.async_api import BrowserType' \
  '    except Exception:' \
  '        return' \
  '' \
  '    original = BrowserType.launch' \
  '' \
  '    async def launch(self, *args, **kwargs):' \
  '        extra = list(kwargs.pop("args", None) or [])' \
  '        kwargs["args"] = extra + [flag for flag in _CHROMIUM_ARGS if flag not in extra]' \
  '        try:' \
  '            return await original(self, *args, **kwargs)' \
  '        except TypeError:  # لو توقيع launch اتغيّر في نسخة Playwright جديدة' \
  '            return await original(self, *args)' \
  '' \
  '    BrowserType.launch = launch' \
  '' \
  '' \
  '_limit_chromium_memory()' \
  '' \
  'from .main import app  # noqa: E402' \
  '' \
  'STATIC = Path(__file__).resolve().parent / "static"' \
  '' \
  'if (STATIC / "index.html").exists():' \
  '    # المسار / في main.py بيرجّع JSON، بنشيله عشان التطبيق يفتح على الجذر' \
  '    app.router.routes = [' \
  '        route' \
  '        for route in app.router.routes' \
  '        if not (getattr(route, "path", None) == "/" and "GET" in (getattr(route, "methods", None) or set()))' \
  '    ]' \
  '    app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="frontend")' \
  > app/serve.py \
 && chown user:user app/serve.py

USER user
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','7860')+'/health',timeout=4)"

# سطر التشغيل: uvicorn على البورت اللي الهوست بيديه في PORT
CMD ["sh", "-c", "uvicorn app.serve:app --host 0.0.0.0 --port ${PORT:-7860}"]
