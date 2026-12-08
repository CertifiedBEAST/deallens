# Feature 1: Settings + Logging + Async LLM Client

> Revision notes. Interview se pehle isko padhna.
> Files: `src/deallens/core/config.py`, `src/deallens/core/logging.py`, `src/deallens/core/llm_client.py`, `scripts/demo_llm_client.py`

**Result:** Same 6 sawal → sequential **6.6 s**, concurrent **1.9 s** (**3.4x fast**).

---

## Big picture

```
.env  ──►  Settings (config.py)  ──►  LLMClient (llm_client.py)  ──►  Azure OpenAI
                                          │
                                          └──► logs (logging.py): tokens, latency
```

Baaki poora DealLens (PDF reading, RAG, reports) AI se **sirf `LLMClient` ke through** baat karega. Kabhi bhi seedha SDK nahi.

---

## 1. `config.py`: saari settings ek jagah

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    azure_openai_endpoint: str
    azure_openai_api_key: SecretStr
    azure_openai_chat_deployment: str = "chat"
    max_concurrent_llm_calls: int = 5
```

| Line | Kya karti hai |
|---|---|
| `class Settings(BaseSettings)` | Pydantic-settings ki class. Fields ki values **khud** environment / `.env` se uthata hai |
| `env_file=".env"` | `.env` file padho |
| `extra="ignore"` | `.env` mein koi extra line ho jo class mein nahi hai, to error mat do |
| `azure_openai_endpoint: str` | `.env` ka `AZURE_OPENAI_ENDPOINT` (capital/small ka fark nahi). **Default nahi diya → required** |
| `: SecretStr` | Print/log karo to `**********`. Asli value sirf `.get_secret_value()` se |
| `= "chat"` | Default value. `.env` mein na ho to ye use hoga |
| `max_concurrent_llm_calls: int = 5` | Type `int` hai, to `.env` ka `"5"` (text) khud number ban jaata hai |

```python
@lru_cache
def get_settings() -> Settings:
    return Settings()
```
`@lru_cache` result yaad rakhta hai. 100 baar call karo, `.env` **ek hi baar** padhi jaayegi, aur poore app mein **same** settings object milega.

### Acha vs Bura
| ❌ `os.environ["X"]` har jagah | ✅ `Settings` class |
|---|---|
| Naam 20 files mein bikhre, typo = crash | Ek list, ek jagah |
| Missing value ka pata tab chalega jab wo line chalegi (shayad 1 ghante baad) | **Startup pe hi** clear error: *"cosmos_key: Field required"* |
| Sab `str`, conversion khud karo | Types automatic |
| `print(key)` = leak | `SecretStr` = safe |

**Interview line:** *"Config ko Pydantic Settings se centralize kiya: startup pe validation (fail fast) aur SecretStr se secrets logs mein leak nahi hote."*

---

## 2. `logging.py`: `print` ki jagah logging

```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
```
Output aisa dikhta hai:
```
15:56:47 INFO    deallens.core.llm_client: chat done: 26 prompt + 23 completion tokens, 2358 ms
   time   level         kaunsi file                      message
```

| Concept | Matlab |
|---|---|
| **Levels** | `DEBUG` < `INFO` < `WARNING` < `ERROR`. `level=INFO` → DEBUG chhupa, baaki dikhega. Production mein noise kam karne ke liye level badal do, code nahi |
| `%(name)s` | Kaunsi file ne log kiya. Har file mein `log = logging.getLogger(__name__)` likhte hain, `__name__` = file ka module naam |
| `httpx`/`httpx2` ko WARNING | OpenAI SDK andar se har HTTP request log karta hai. Ye noise hai, isliye chup karaya |

**`print` kyun nahi?** Na time, na level, na file ka naam, aur production mein band nahi kar sakte. Phase 5 mein yahi `log.info(...)` calls **Azure Application Insights** mein jaayengi = resume ka **"telemetry"**.

---

## 3. `llm_client.py`: sabse important file

### 3a. `ChatResult` (dataclass)
```python
@dataclass
class ChatResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
```
SDK ka response bahut bada aur complex object hota hai. Hum sirf **4 kaam ki cheezein** nikaal ke ek saaf object banate hain. `@dataclass` = `__init__` wagera Python khud likh deta hai.

### 3b. `__init__`: client ek baar banao
```python
self._client = AsyncAzureOpenAI(..., max_retries=5, timeout=60)
self._semaphore = asyncio.Semaphore(settings.max_concurrent_llm_calls)
```
| Cheez | Kyun |
|---|---|
| `AsyncAzureOpenAI` | **Async** version. `await` kar sakte hain, aur wait ke time dusra kaam ho jaata hai |
| `max_retries=5` | `429 Too Many Requests` ya `5xx` server error aaye to SDK **khud** ruk ke dobara try karta hai, har baar zyada der ruk ke (**exponential backoff**: ~1s, 2s, 4s...). Khud retry loop likhne ki zaroorat nahi |
| `timeout=60` | 60 sec mein jawab na aaye to fail. Warna request hamesha latki reh sakti hai |
| `_client` (underscore) | Convention: "ye andar ki cheez hai, bahar se mat chhuo" |
| Client **ek baar** banaya | Har call pe naya client = har baar naya connection = slow. Ek client = connections reuse |

### 3c. Semaphore: concurrency limit
```python
async with self._semaphore:
    response = await self._client.chat.completions.create(...)
```
Semaphore = **5 tokens wala dabba**. Har call andar jaane se pehle ek token leti hai, kaam khatam hone pe wapas rakhti hai. Dabba khaali ho to agli call **wait** karti hai.

```
Call 1-5: andar ✅ (5 tokens gaye)
Call 6:   wait ⏳ (dabba khaali)
Call 2 khatam → token wapas → Call 6 andar ✅
```
**Kyun:** 1000 PDFs ek saath bheje to Azure `429` dega (quota limit: tumhara 50K tokens/minute). Semaphore + retry = system tootega nahi, bas thoda dheere chalega.

### 3d. Latency + token logging
```python
start = time.perf_counter()
response = await ...
latency_ms = (time.perf_counter() - start) * 1000
log.info("chat done: %d prompt + %d completion tokens, %.0f ms", ...)
```
- **Tokens = paisa.** Har call ka hisaab, taaki cost per document nikaal sakein.
- **Latency = speed ka saboot.** Resume ka *"cut retrieval latency by 25%"* tabhi bol sakte ho jab **pehle aur baad** ka number measured ho.
- `log.info("... %d ...", value)` style (f-string nahi): agar INFO level band hai to string banti hi nahi, thoda efficient.

### 3e. `embed()`: batch mein
```python
response = await self._client.embeddings.create(model=..., input=texts)  # texts = list
```
**Ek request mein poori list** bhejte hain. 100 chunks = 1 request, 100 requests nahi. Fast aur kam 429.

### 3f. `close()`
Network connections band karta hai. Demo mein `try/finally` mein hai, taaki error aaye tab bhi band ho.

---

## 4. Demo: async ka jaadu

```python
# Sequential
for q in QUESTIONS:
    await llm.chat(ask(q))          # ek khatam → tab agla

# Concurrent
results = await asyncio.gather(*(llm.chat(ask(q)) for q in QUESTIONS))
```

| | Kya hota hai | Time |
|---|---|---|
| Sequential | Waiter ek table pe khaana aane tak khada | 6 × ~1s = **6.6 s** |
| `gather` | Waiter sab tables ka order deta hai, phir sabka wait **ek saath** | ~**1.9 s** |

- `asyncio.gather(a, b, c)` = teeno shuru karo, **sab** khatam hone ka wait karo, results **same order** mein do.
- `*( ... for q in ...)` = generator se saari calls bana ke gather mein daal do.
- `asyncio.run(main())` = event loop (waiter ka manager) shuru karo aur `main` chalao.

**Concurrency vs Parallelism:** Yahan ek hi thread (ek waiter) hai. Kaam "ek saath" nahi ho raha, bas **wait ka time waste nahi ho raha**. Ye **I/O-bound** kaam (network wait) ke liye best hai. CPU-heavy kaam (jaise badi image processing) mein async se fayda nahi, wahan multiprocessing chahiye.

---

## Interview questions (bina dekhe answer do)

1. `os.environ` ki jagah Pydantic Settings kyun use kiya?
2. `SecretStr` kya karta hai? Asli value kaise milti hai?
3. Async kab fayda deta hai aur kab nahi?
4. Semaphore kya hai? Uske bina 1000 documents pe kya hoga?
5. 429 error aaye to tumhara system kya karta hai?
6. Har LLM call pe tokens aur latency kyun log karte ho?
7. Embeddings ek-ek text ki jagah batch mein kyun bhejte ho?
8. Concurrency aur parallelism mein kya fark hai?
9. LLM ke liye wrapper class kyun banayi, SDK seedha kyun nahi use kiya?

## Experiment
`.env` mein `MAX_CONCURRENT_LLM_CALLS=1` daal ke demo chalao. Concurrent time kya hua? Kyun? (Phir line hata dena.)
