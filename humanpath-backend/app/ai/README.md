# HumanPath – AI Agents (Member 3)

العقل بتاع الـ personas: Gemini بيقرر كل persona هتعمل إيه في المتصفح، وبيحلل النتايج في الآخر.
مبني **فوق** الـ Browser Engine بتاع Kareem (`app/browser`) من خلال الـ hooks اللي هو عاملها، من غير ما يغيّر في ملفاته حاجة.

## التشغيل

```bash
cd humanpath-backend
pip install -r requirements.txt
python -m playwright install chromium
```

اعمل ملف `humanpath-backend/.env` وحط فيه المفتاح (ما يترفعش على GitHub):

```
GEMINI_API_KEY=your-free-key-from-aistudio.google.com/apikey
```

بعدين شغّل السيرفر عادي (`uvicorn app.main:app --port 8000`). `GET /health` بيبيّن:
`"ai": {"ai": "gemini", "orchestrator": "langgraph", ...}`.
من غير مفتاح (أو `HUMANPATH_AI=off`) نفس الـ graph بيشغّل الـ agents الـ rule-based بتاعة Kareem.

## إزاي شغال

```
LangGraph:  START → decide_mode → run_agents → quality_gate ─(الـ AI وقع)→ run_agents (rule-based)
                                                          └─(تمام)──────→ report → END
```

| الملف | الدور |
|---|---|
| `orchestrator.py` | الـ **Orchestrator** (LangGraph): يقرر AI ولا rules، يوزّع الشغل (persona = browser + agent بالتوازي عبر `BrowserRunner`)، يعيد التشغيل لو الـ AI وقع، ويكتب `run["ai"]` |
| `planner.py` | `LLMPlanner` = عقل كل persona (hook `planner_factory`). بيوصف الصفحة زي ما الـ persona شايفاها، يسأل Gemini، يتحقق من الإجابة، ويرجّع `Action`. لو Gemini فشل الخطوة دي بتتعمل بالـ `HeuristicPlanner` |
| `analyst.py` | **Main Analysis Agent** (hook `enrichers`): يحوّل اللي الـ personas حسّوا بيه لـ issues (`AI-xxxxxx`)، ويعيد كتابة السبب/التأثير/الحل/الكود، ويكتب `run["ai_summary"]` و `run["ai_priorities"]` |
| `prompts.py` | الـ **System Prompts**: persona لكل نوع مستخدم + الـ agent + الـ analyst |
| `llm.py` | **Gemini API**: rate limit مشترك، retry على 429، تغيير الموديل على 404/500/503، JSON دايمًا |
| `config.py` | الإعدادات من `.env` |

### قواعد الأمان في الـ AI
- الـ id اللي Gemini يختاره لازم يكون موجود في الصفحة، وإلا الخطوة دي rule-based.
- الـ keyboard persona مش بتشوف ولا تقدر تضغط حاجة مش بتتوصّل بـ Tab.
- حقول الكارت عمرها ما بتتملى (الـ agent بيقف عند خطوة الدفع).
- "نجحت" لازم يبقى عليها دليل ظاهر في الصفحة، وإلا بتتسجّل مشكلة "No clear confirmation".
- صبر الـ persona بيتحسب بوقت المستخدم بس (وقت انتظار Gemini مش محسوب).
- الـ Analyst مش بيغيّر الـ codes أبدًا (عشان المقارنة قبل/بعد) ومش بينزّل severity لـ issue من الـ detectors.

## الإعدادات (`.env`)

| المتغير | الافتراضي | |
|---|---|---|
| `GEMINI_API_KEY` | — | من غيره = rule-based |
| `HUMANPATH_AI` | `auto` | `off` يقفل الـ AI |
| `AGENT_MODEL` / `ANALYST_MODEL` | `gemini-flash-lite-latest` / `gemini-flash-latest` | |
| `LLM_RPM` | `12` | طلبات في الدقيقة لكل الـ agents مع بعض |
| `AI_MAX_FAILURES` | `3` | بعدها الـ agent يكمّل rule-based |
| `AI_AGENT_TIMEOUT` | `480` | ثواني لكل agent (الـ LLM أبطأ من الـ rules) |
| `AI_ANALYST` | `true` | `false` يقفل الـ Main Analysis Agent |

## الـ Tests

`python -m pytest -q tests/test_ai.py` — بـ LLM وهمي (من غير مفتاح ولا نت): تحقق من الإجابات، الـ fallback،
الـ keyboard، الدفع، الصبر، الـ analyst، وتشغيل حقيقي في Chromium على `demo_site/bad` و `good` عبر الـ LangGraph.
