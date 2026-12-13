# DocuMind

Интелигентен асистент за техническа документация. Качвате ръководства, задавате въпроси и получавате отговор с посочени източници (LLM + RAG).

Курсов проект по „Въведение в технологиите на изкуствения интелект“, ФИТ, ТУ – София.

## Какво може

- Приема PDF, DOCX, TXT и MD файлове до 20 MB.
- Отговаря в чат, като отговорът излиза постепенно.
- Показва източниците (документ и страница). При клик се вижда използваният текст.
- „Documents only“: отговаря само от качените документи, без интернет.
- При изключен режим може да търси в интернет и да чете уеб страници.
- Помни последните 5 реплики на разговора.
- Има светла и тъмна тема.

## Как работи

1. Документът се чете и се разделя на малки парчета (chunks).
2. Всяко парче се превръща в числов вектор (embedding) и се пази в ChromaDB.
3. При въпрос се намират най-близките по смисъл парчета.
4. Езиковият модел пише отговора от тях. Извън режима „Documents only“ сам решава дали да търси в документите или в интернет.

| Папка | Съдържание |
|---|---|
| `api/` | FastAPI endpoints за чат, документи и настройки |
| `ingestion/` | четене и разделяне на документите |
| `rag/` | векторната база |
| `services/` | асистентът, езиковият модел, паметта на разговора |
| `tools/` | търсене в документите, в интернет и четене на сайтове |
| `web/` | интерфейсът (HTML, CSS, JavaScript) |
| `evaluation/` | въпросите и скриптът за оценка |
| `tests/` | автоматични тестове |

## Инсталация

Трябват ви:

- Python 3.11 (тестван с 3.11.9);
- един доставчик на модели: [Ollama](https://ollama.com), [LM Studio](https://lmstudio.ai) или OpenAI;
- по желание [SearXNG](https://docs.searxng.org) за търсене в интернет.

macOS / Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp example.env .env
```

Windows (PowerShell):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item example.env .env
```

## Настройка

Всичко се настройва в `.env`. Стойностите там имат предимство пред променливите на средата.

| Променлива | Значение |
|---|---|
| `PROVIDER` | `ollama`, `lmstudio` или `cloud` |
| `MODEL` | модел за чата; трябва да поддържа извикване на инструменти (tool calling) |
| `API_KEY` | нужен само за `cloud` |
| `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL` | модел за векторите |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | размер на парчетата и припокриване |
| `RETRIEVER_TOP_K` | колко парчета се подават на модела |
| `SEARXNG_HOST` | адрес на SearXNG, по подразбиране `http://127.0.0.1:8080` |

`example.env` е настроен за LM Studio. За Ollama:

```
PROVIDER=ollama
MODEL=qwen3:1.7b
EMBEDDING_PROVIDER=ollama
EMBEDDING_MODEL=embeddinggemma:300m
```

и изтеглете моделите с `ollama pull`.

## SearXNG (Web Search)

За интернет търсене е необходим работещ [Docker](https://www.docker.com/) и SearXNG контейнер.

**1. Стартиране на SearXNG**

От основната директория на проекта изпълнете:

```bash
docker run -d -p 8080:8080 -v "${PWD}/searxng:/etc/searxng" --name searxng_container searxng/searxng
```
Windows CMD: заменете ${PWD} с %cd%.

**2. Настройка**

Отворете searxng/settings.yml и добавете или проверете следните настройки:
```
use_default_settings: True
server:
    secret_key: "RandomTextForSecretKey"
    bind_address: "0.0.0.0"
search:
    formats:
        - html
        - json
```
**3. Конфигурация на DocuMind**

В .env задайте:
SEARXNG_HOST=http://127.0.0.1:8080


Важно: SearXNG Docker контейнерът трябва да работи във фонов режим, за да е достъпно интернет търсенето.

## Стартиране

```bash
python main.py
```

Отваря се http://127.0.0.1:8000. Качете документ с бутона **Upload document** и задайте въпрос.

## Оценка

Въпросите са в `evaluation/questions.json`. Те са за примерния `evaluation/sample_document.md`, така че първо го качете.

```bash
python -m evaluation.evaluate --baseline
```

Сравнение на настройки (`CHUNK_SIZE:RETRIEVER_TOP_K`), без работещ сървър. Ползва файловете в `data/documents`:

```bash
python -m evaluation.evaluate --configs 400:3,800:5,1200:5
```

Резултатът се записва в `evaluation/results.md`.

| Метрика | Какво измерва | Цел |
|---|---|---|
| `keyword_recall` | дял на очакваните думи в отговора; при въпрос без отговор в документите – дали ботът отказва | ≥ 0.7 |
| `source_ok` | дали очакваният документ е сред източниците | ≥ 0.8 |
| `seconds` | време за отговор | – |

`--baseline` пита и самия модел без документи, за сравнение. С `LANGFUSE_ENABLED=true` и ключовете в `.env` резултатите отиват и в Langfuse.

За собствени ръководства добавете въпроси с `expected_keywords` и `expected_source` (по желание `expected_page`), или `expect_refusal: true`.

## Тестове

```bash
python -m pytest tests
```

Не искат модел и интернет. Скриптовете `test_document_tool`, `test_web_tool` и `test_web_reader_tool` са ръчни проверки с истински услуги и се пускат така: `python -m tests.test_web_tool`.

GitHub Actions пуска тестовете при всеки push и pull request. Оценката се пуска само ако има secret `LLM_API_KEY`.

## Ограничения

- Сканирани PDF файлове без текст не се четат (няма OCR).
- DOCX, TXT и MD нямат страници и източникът им винаги е „Page 1“.
- Историята на разговорите се пази само в паметта и изчезва при рестарт.
- Документ не може да се изтрие от интерфейса.
- Няма потребители и вход. Не публикувайте приложението в интернет.
- Моделът може да греши. Проверявайте отговорите по източниците.
- Оценката по ключови думи е груба и не замества прегледа на отговорите.
