# Job Radar — București & Remote (IT Support & Data Center)

Tool automat 24/7 care scanează mai multe surse de joburi în paralel, filtrează zgomotul (limbi excluse, senioritate greșită, orașe din afara zonei), elimină duplicatele și trimite **alerte imediate pe Telegram** + actualizează un **Dashboard web static pe GitHub Pages**.

---

## Ce face

- **Scanare automată 24/7** la fiecare ~20 de minute prin **GitHub Actions** (cost: **0 lei**).
- **Surse active imediat (fără chei API):**
  - `peviitor.ro` (agregator open-source românesc direct din paginile de cariere ale companiilor)
  - `devjob.ro` (joburi IT din România, inclusiv salarii și mod de lucru)
  - **Direct din ATS-urile companiilor** (`Greenhouse`, `SmartRecruiters`, `Ashby`, `Workday`, `Lever`) — Bitdefender, Onapsis, IONOS, ING Hubs Romania, SOTI, FLSmidth, LSEG, NXP, Genpact, Endava, Bosch, AECOM, UiPath, Sophos, Percona, Supabase, Cloudflare, Canonical etc. *(aici apar joburile cel mai repede!)*
  - `remotive.com`, `himalayas.app`, `jobicy.com` (filtrate strict pentru Remote România / EMEA / Worldwide)
- **Surse opționale (cu cheie API gratuită în GitHub Secrets):**
  - **Jooble API (`ro.jooble.org`)** — acoperire excelentă pe firme mici și medii din București
  - **JSearch API (RapidAPI / Google for Jobs)** — prinde anunțuri indexate de pe LinkedIn / eJobs / BestJobs; limitat automat la o rulare la 4 ore ca să rămână 100% în planul gratuit (~200 cereri/lună)
- **Filtrare inteligentă (profilul tău preconfigurat în `profiles/default.yaml`):**
  - **Locație:** București (on-site / hybrid) + Remote eligibil din România / EMEA.
  - **Senioritate diferențiată:**
    - *IT Support / Helpdesk / Service Desk / Desktop / Field Support / NOC* → **Junior & Mid** (exclude Senior/Lead/Manager/Intern).
    - *Data Center (Technician / Engineer / Operations / NOC)* → **toate nivelurile, inclusiv Senior**.
  - **Limbi:** Exclude automat joburile care cer **Germană, Olandeză (Dutch), Franceză, Italiană, Poloneză** etc. și evidențiază cu badge `🇪🇸 Spaniola` + bonus de scor joburile care cer Spaniolă.
- **Anti-flood la pornire:** La prima rulare cu Telegram activat trimite **1 singur mesaj rezumat** cu top potriviri + link la Dashboard; după aceea trimite **alertă individuală imediată** pentru fiecare job nou.
- **Dashboard Web pe GitHub Pages (`docs/`):** Căutare, filtre pe categorie/mod de lucru/Spaniolă/ultimele 24h, plus statusuri locale (*Salvat / Aplicat / Ascuns*) cu export/import JSON.

---

## Setup rapid (5 minute)

### 1. Creează botul Telegram (obligatoriu pentru alerte)
1. Deschide Telegram și caută **`@BotFather`**.
2. Trimite `/newbot`, alege un nume (ex. `Job Radar Bot`) și un username (ex. `meu_job_radar_bot`).
3. Copiază **token-ul** primit → acesta este `TELEGRAM_BOT_TOKEN`.
4. Trimite un mesaj `/start` noului tău bot (important — altfel botul nu are voie să îți scrie primul!).
5. Află-ți `TELEGRAM_CHAT_ID`: deschide `@userinfobot` (sau `@RawDataBot`) pe Telegram și copiază numărul din câmpul `Id`.

### 2. Adaugă secretele în GitHub
Mergi în repository-ul tău pe GitHub → **Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Obligatoriu? | De unde îl iei |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | **Da** | De la `@BotFather` pe Telegram |
| `TELEGRAM_CHAT_ID` | **Da** | ID-ul tău numeric de Telegram (ex. de la `@userinfobot`) |
| `JOOBLE_API_KEY` | Opțional (recomandat) | Gratuit pe [ro.jooble.org/api/about](https://ro.jooble.org/api/about) |
| `JSEARCH_API_KEY` | Opțional | Plan gratuit (200 req/lună, fără card) pe [openwebninja.com/api/jsearch](https://www.openwebninja.com/api/jsearch) sau [RapidAPI JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch/pricing) |

### 3. Activează Dashboard-ul pe GitHub Pages (1 click)
1. Mergi la **Settings → Pages**.
2. La **Build and deployment → Source**, alege **Deploy from a branch**.
3. Selectează branch **`main`** și folder **`/docs`**, apoi apasă **Save**.
4. În ~1 minut, dashboard-ul va fi live la `https://<username>.github.io/<repo>/`.

### 4. Programează scanarea punctuală la 20 min prin `cron-job.org` (gratuit)
Cron-ul intern din GitHub Actions poate sări peste rulări cu orele; cu `cron-job.org` pornește punctual din 20 în 20 de minute:
1. Creează un **Fine-grained Personal Access Token** pe GitHub ([github.com/settings/personal-access-tokens/new](https://github.com/settings/personal-access-tokens/new)):
   - **Repository access:** `Only select repositories` → selectează doar `job-radar`
   - **Repository permissions:** `Actions` → **Read and write** *(nimic altceva!)*
2. Pe [cron-job.org](https://console.cron-job.org/) creează un nou Cronjob:
   - **URL:** `https://api.github.com/repos/<username>/job-radar/actions/workflows/scan-jobs.yml/dispatches`
   - **Execution schedule:** `Every 20 minutes` *(ex. Custom → minute `0, 20, 40`)*
   - Tab-ul **Advanced**:
     - **Request method:** `POST`
     - **Headers:**
       - `Authorization`: `Bearer <TOKENUL_TAU_GITHUB>`
       - `Accept`: `application/vnd.github+json`
       - `Content-Type`: `application/json`
       - `X-GitHub-Api-Version`: `2022-11-28`
     - **Request body:** `{"ref":"main"}`
3. Apasă **Test run** → un răspuns **`204 No Content`** confirmă că GitHub a pornit scanarea!

### 5. Testează imediat
Mergi la tab-ul **Actions → Job Radar Scan (24/7) → Run workflow** (sau folosește **Test run** din `cron-job.org`). Vei primi primul mesaj pe Telegram în ~30 de secunde!

---

## Cum îl pot folosi și prietenii tăi

1. Copiază [`profiles/_template.yaml`](profiles/_template.yaml) într-un fișier nou (ex. `profiles/alex.yaml`) și setează `enabled: true`.
2. Ajustează orașul, rolurile, limbile și `chat_id_env` (ex. `TELEGRAM_CHAT_ID_ALEX`).
3. Adaugă secretul `TELEGRAM_CHAT_ID_ALEX` în GitHub Secrets și în `.github/workflows/scan-jobs.yml` (sau prietenul își poate da **Fork** la repo cu propriile secrete).
4. Pentru a urmări companii suplimentare direct din ATS, adaugă-le în [`config/companies.yaml`](config/companies.yaml).

---

## Rulare locală & teste

```bash
pip install -r requirements.txt

# Rulare teste unitare
python -m unittest discover -s tests -v

# Scanare locală fără să trimită mesaje pe Telegram
python -m src.main --dry-run --no-save
```
