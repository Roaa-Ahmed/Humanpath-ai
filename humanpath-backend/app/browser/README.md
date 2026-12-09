# HumanPath – Browser Engine (Member 4)

المتصفح الحقيقي اللي الـ AI Agents بتستخدمه عشان تجرّب الموقع فعلًا (Playwright + قراءة الـ DOM + screenshots + log لكل خطوة).
الـ engine ده بيحل مكان الـ simulation اللي كان في `Engine._simulate`، وبيطلّع **نفس الـ events ونفس شكل الـ issues**،
فالـ React front-end مش محتاج أي تعديل.

## تشغيل سريع

```bash
cd humanpath-backend
pip install -r requirements.txt
python -m playwright install chromium          # مرة واحدة

# 1) من غير سيرفر: جرّب على الموقعين التجريبيين (bad = فيه مشاكل UX متعمّدة، good = نفس الموقع متصلّح)
python demo_site/serve.py 8765 &
python -m app.browser.cli --url http://127.0.0.1:8765/bad/ --also http://127.0.0.1:8765/good/ \
       --goal signup --allow-private --fast

# 2) الـ API كالعادة (الفرونت يشتغل زي ما هو)
HUMANPATH_ALLOW_PRIVATE=1 uvicorn app.main:app --port 8000      # ALLOW_PRIVATE بس لو بتختبر موقع على جهازك

# 3) الـ tests
python -m pytest -q
```

لو Playwright أو Chromium مش موجودين، الـ API بيرجع للـ simulation القديم **ويكتب ده بوضوح** (`run.engine = "simulation"` + `run.engine_note`)،
عشان محدش يفتكر إن البيانات حقيقية. `GET /health` بيقولك أنهي engine شغال.

## الملفات

| ملف | شغلته |
|---|---|
| `security.py` | منع الوصول للشبكة الداخلية (SSRF): بيرفض localhost / 169.254.* / file: ... قبل التشغيل **وعلى كل request** بيعمله المتصفح (redirects كمان) |
| `config.py` | بروفايل المتصفح لكل persona (الشاشة، موبايل، keyboard-only، صبر الـ persona) + تعريف الـ goals + الإعدادات |
| `js/snapshot.js` | بيتحقن في الصفحة: قراءة العناصر التفاعلية، الـ accessible names، الـ focus، تباين الألوان (WCAG)، رسائل أخطاء الفورم، تغطية العناصر |
| `observer.py` | بيحقن الـ JS ويرجّع `Observation` |
| `actions.py` | Click / Type / Select / Check / Scroll / Press / Hover / Back / Navigate + probe_keyboard + probe_form، وبيقيس **هل الأكشن غيّر حاجة فعلًا** |
| `detectors.py` | قواعد الكشف: evidence خام ← `Finding` (functions صغيرة سهلة الـ unit test) |
| `catalog.py` | بيحوّل الـ Findings لـ issue كامل (title, cause, impact, fix, fix_code, severity) |
| `planner.py` | بيقرر الأكشن الجاي. `Planner` = نقطة الربط مع Member 3. `HeuristicPlanner` شغال من غير LLM |
| `session.py` | persona واحدة = browser context واحد: observe ← detect ← plan ← act ← record |
| `recorder.py` | screenshots (العنصر المشكلة متحدّد بأحمر) + `trace-<persona>.json` لكل agent |
| `runner.py` | بيشغّل كل الـ personas بالتوازي ويدمج النتائج ويبعت الـ SSE events |
| `cli.py` | تشغيل من التيرمنال + مقارنة قبل/بعد |

الناتج بعد كل run في `data/runs/<run_id>/`: الـ screenshots، `trace-<persona>.json` (كل خطوة + console errors + failed requests)،
و`run.json` (الـ issues النهائية). والـ API بيقدّمهم: `/static/runs/<run_id>/<file>.jpg` و`GET /api/runs/{id}/trace/{persona}`.

## الـ Personas ← المتصفح

| persona | المتصفح | بيعمل إيه |
|---|---|---|
| `new_user` | Desktop 1366×768 | بيقرا أول شاشة، يدوّر على الزرار الرئيسي، يملا الفورم ببيانات تجريبية |
| `confused_user` | Desktop | بيتفرّج على المنيو، يدخل صفحة غلط، يرجع Back، وبعدين يحاول المهمة |
| `keyboard_lowvision` | 640×400 @2x (= zoom 200% حسب WCAG reflow)، keyboard فقط | بيدوس Tab ويفحص الـ focus، ويفعّل الزرار بالكيبورد بس |
| `mobile_impatient` | iPhone 13، touch (tap)، صبر 45 ثانية | بيعمل scroll سريع، يدوس tap، ويستسلم لو اتأخر |

## اللي بيكتشفه (كله من evidence حقيقي، مفيش أرقام متألفة)

زرار مش بيعمل حاجة · زرار متغطي بعنصر تاني (sticky bar مثلًا) · زرار تحت الـ fold · الزرار الرئيسي مش بيتوصّله بالكيبورد · focus مش باين ·
focus trap · مفيش skip link · حقول من غير label · أخطاء الفورم مش بتتقرا لـ screen reader · فورم بيفشل من غير أي رسالة ·
قواعد الباسورد مخفية · نوع input غلط · مفيش autocomplete · alt ناقص · تباين ألوان ضعيف · مفيش `lang` · zoom ممنوع ·
horizontal scroll · مفيش viewport meta · أهداف لمس أصغر من 44px · روابط غامضة ("Learn more" ×4) · صفحة dead-end · Back بيبوّظ ·
بحث بنتيجة فاضية من غير مخرج · onboarding من غير Skip · صور مكسورة · أخطاء JS في الـ console · requests فاشلة · بطء تحميل / بطء استجابة ·
الموقع مش بيفتح · المهمة اتسابت / خطواتها كتير.

كل finding بيتصوّر له screenshot والعنصر متحدّد، والـ issues المتشابهة بتتدمج (`found_by` فيها كل الـ personas اللي لقوها).

## الربط مع باقي التيم

### Member 3 (AI Agents) — ركّب الـ LLM مكان الـ heuristic

`BrowserRunner(planner_factory=...)`. الـ Planner بياخد ويرجّع حاجة واحدة:

```python
from app.browser import Action, Planner, PlannerContext, BrowserRunner

class LLMPlanner:                                   # skeleton: ده شكل الـ interface بس
    def __init__(self, profile, goal): ...          # system prompt للـ persona هنا
    async def next_action(self, ctx: PlannerContext) -> Action:
        page = ctx.obs.summary()                    # url, title, text, والعناصر بـ id ثابت (ملخّص صغير للـ LLM)
        # ... كلّم الـ LLM بـ persona + goal + page + ctx.history ...
        return Action("click", target="12", label="Clicking the signup button",
                      reason="why the persona chose this", goal_click=True)
        # أو: Action("type", target="7", text="..."), Action("scroll", dy=500), Action("back"),
        #     Action("finish", goal_reached=True, meta={"reason": "..."})

runner = BrowserRunner(planner_factory=lambda profile, goal: LLMPlanner(profile, goal))
```

- `target` لازم يكون `id` من `ctx.obs.elements` الأخيرة (الـ ids بتتغير بعد كل صفحة جديدة).
- الـ **detectors شغالة لوحدها** بغض النظر مين الـ planner، فالـ LLM مش محتاج يكتشف المشاكل، دوره يتصرف زي المستخدم.
- ممكن تلفّ `HeuristicPlanner` كـ fallback لو الـ LLM فشل أو الـ API key مش موجود.
- الـ Main Analysis Agent: `BrowserRunner(enrichers=[fn])` حيث `async fn(issues, outcomes, run) -> issues`. بيستلم الـ issues المدموجة
  (فيها `evidence`) وتقدر تعيد كتابة `likely_cause / impact / suggested_fix` أو تدمج وتصنّف. لو رجّعت نفس المفاتيح الفرونت هيشتغل.
- لحد ما تخلص، الـ pipeline كله شغال بالـ heuristic planner.

### Member 5 (QA / Scoring)

- الـ severity في `catalog.py`: `CATALOG[code].severity` + `SEVERITY_RULES` (قواعد حسب الـ evidence) + `BLOCKER_CODES`
  (أي finding ده بيوقف persona عن المهمة بيبقى `critical` تلقائي).
- الـ score في `Engine.build_summary` (`SEVERITY_WEIGHT`، `FAILED_TASK_PENALTY = 12` لكل persona فشلت).
- كل `detector` function صغيرة ومتختبرة بـ fake Observation (شوف `tests/test_detectors.py`)، فإضافة قاعدة جديدة = function + سطر في `catalog.py` + test.
- Before/After: `POST /api/runs/{id}/retest` أو `--also` في الـ CLI. الـ codes ثابتة (مش بتتغير بين run و run)، فالمقارنة بتطلّع fixed / remaining / new.
- `demo_site/bad` و`demo_site/good` عشان تجارب الـ demo من غير ما تعتمد على موقع خارجي. `tests/test_integration.py` بيتأكد إن `bad` بيطلّع المشاكل المتوقعة و`good` بيطلّع صفر.

## الأمان

- **SSRF:** الـ API بيرفض (HTTP 422) أي URL داخلي أو غير http(s)، وبيتراجع على كل request من المتصفح. `HUMANPATH_ALLOW_PRIVATE=1` للتطوير على جهازك فقط، متشغّلوش على سيرفر مشترك.
- **الفورمز:** الـ agents بتملا الفورم ببيانات تجريبية (`@example.com`، أرقام 555) وبتعمل submit. اختبروا مواقعكم أنتم بس.
  الفورم اللي فيه بيانات كارت **عمره ما بيتملى أو بيتبعت** (الـ agent بيقف عند خطوة الدفع). `HUMANPATH_ALLOW_SUBMIT=0` بيمنع أي submit.
- الـ `probe_form` بيعمل submit فاضي للفورم (عشان يشوف رسالة الخطأ) بس لو فيه حقول `required`، ومش بيتعمل لو الـ submit مقفول.

## حدود معروفة (بصراحة)

- اتجرّبت على الموقعين التجريبيين بس (الـ sandbox اللي اتبنت فيه مفيهوش وصول لمواقع خارجية). **جرّبها على موقعين-تلاتة حقيقيين قبل الديمو** وراجع الـ false positives.
- مواقع فيها login / CAPTCHA / OTP: الـ agent مش هيعدّيهم وهيتسجّل إنه مقدرش يكمل. Cookie banner بيتغطّى عليه الزرار هيتسجّل `FUNC-CLICK-BLOCKED`.
- الـ `HeuristicPlanner` بيعتمد على كلمات الـ goal (EN/AR جزئيًا في `config.GOALS`)، مش بيفهم موقع بلغة تانية أو CTA بدون نص.
- الـ iframes (زي بوابات الدفع) والـ shadow DOM مش بتتفحص. التباين بيتخطّى العناصر اللي خلفيتها صورة/gradient.
- zoom 200% متحاكي بتصغير الـ viewport (Playwright مفيهوش browser zoom حقيقي).
- الـ `UX-TASK-ABANDONED` للـ mobile بيتحسب بالوقت الفعلي للـ agent (بما فيه pauses الـ persona)، فالـ 45 ثانية تقريبية.
