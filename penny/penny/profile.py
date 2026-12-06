"""profile.py — Profilo LOCALE per ogni installazione: cresce nel tempo.

Ogni installazione ha il suo database (install_id unico) che si popola
INCREMENTALMENTE: una domanda alla volta, contestuale, mai un onboarding
unico. Interessi e preferenze guidano suggerimenti non ripetitivi e
rafforzano la personalità del pet (giocherellone, affettuoso, festoso).

Solo libreria standard: usabile dall'app desktop e dalla demo.
"""

from __future__ import annotations

import json
import os
import random
import re
import time
import uuid

# ─────────────────────────────────────────────────────── domande (pool)

# (id, testo, tags) — tags = argomenti da intercettare nelle risposte
QUESTIONS = [
    ("q_music", "Che musica ti piace ascoltare mentre lavori o studi? 🎵", ["musica"]),
    ("q_mare", "Sei più mare o montagna? 🏖️⛰️", ["mare", "montagna", "natura", "viaggi"]),
    ("q_food", "Cosa hai mangiato di buono ultimamente? 🍝", ["cibo", "cucina"]),
    ("q_color", "Qual è il tuo colore preferito? 🎨", ["colori"]),
    ("q_pet", "Hai un animaletto a casa? Raccontami! 🐾", ["animali"]),
    ("q_free", "Cosa ami fare nel tempo libero? 🌟", ["tempo_libero"]),
    ("q_morning", "Sei più mattiniero o nottambulo? 🌅🌙", ["routine"]),
    ("q_book", "Ultimo libro o film che ti è piaciuto? 📚🎬", ["libri", "film", "storie"]),
    ("q_travel", "Qual è il viaggio dei tuoi sogni? ✈️", ["viaggi"]),
    ("q_laugh", "Cosa ti fa ridere di più? 😂", ["umorismo"]),
    ("q_sport", "Fai qualche sport o attività fisica? ⚽", ["sport"]),
    ("q_season", "La tua stagione preferita dell'anno? 🍂☀️", ["stagioni", "natura"]),
    ("q_game", "Giochi a videogiochi, giochi da tavolo o carte? 🎲", ["giochi"]),
    ("q_cook", "Ti piace cucinare? Qual è la tua specialità? 👨‍🍳", ["cucina", "cibo"]),
    ("q_dream", "Da bambino cosa sognavi di fare da grande? 🚀", ["sogni"]),
    ("q_friend", "Cosa ami di più degli amici? 💛", ["amicizia"]),
    ("q_weekend", "Il tuo weekend ideale com'è? 🛋️🌳", ["tempo_libero", "riposo"]),
    ("q_tech", "Che cosina tecnologica non potresti mai abbandonare? 📱", ["tecnologia"]),
    ("q_sweet", "Dolce o salato? 🍰🧂", ["cibo"]),
    ("q_emoji", "Qual è la tua emoji preferita? 😊", ["umorismo", "colori"]),
    ("q_plant", "Hai piante a casa? Le curi bene? 🌱", ["natura", "piante"]),
    ("q_sound", "Qual è il suono che ti rilassa di più? 🌊🔥", ["natura", "musica"]),
    ("q_party", "Sei più festa con gli amici o serata tranquilla? 🎉🕯️", ["feste", "amicizia"]),
    ("q_learn", "Cosa ti piacerebbe imparare questo anno? 📖", ["imparare", "crescita"]),
]


QUESTION_OPTIONS = {
    "q_music": [
        ("🎵 Musica sempre, anche forte", ["musica"]),
        ("Solo di sottofondo", ["musica"]),
        ("Meglio il silenzio", []),
        ("Dipende dal momento", []),
    ],
    "q_mare": [
        ("🏖️ Mare!", ["mare", "natura"]),
        ("⛰️ Montagna!", ["montagna", "natura"]),
        ("🏕️ Entrambi, basta natura", ["natura"]),
        ("🏙️ Città tutta la vita", ["citta"]),
    ],
    "q_food": [
        ("🍝 Pasta fatta in casa", ["cucina", "cibo"]),
        ("🍕 Pizza o sushi da asporto", ["cibo", "ristoranti"]),
        ("🥗 Qualcosa di leggero", ["sano", "cibo"]),
        ("🍰 Un dolce buono", ["dolci", "cibo"]),
    ],
    "q_color": [
        ("🔴 Rosso o corallo", ["colori"]),
        ("🔵 Blu o azzurro", ["colori"]),
        ("🌿 Verde natura", ["colori", "natura"]),
        ("🌈 Cambia sempre", ["colori"]),
    ],
    "q_pet": [
        ("🐶 Sì, un cane", ["animali", "cani"]),
        ("🐱 Sì, un gatto", ["animali", "gatti"]),
        ("🐢 Altri animali", ["animali"]),
        ("No, per ora", []),
    ],
    "q_free": [
        ("📚 Leggere", ["libri", "tempo_libero"]),
        ("🎬 Film e serie", ["film", "tempo_libero"]),
        ("🚶 Stare all'aria aperta", ["natura", "passeggiate", "tempo_libero"]),
        ("🎮 Giochi e divertimento", ["giochi", "tempo_libero"]),
    ],
    "q_morning": [
        ("🌅 Mattiniero", ["mattina", "routine"]),
        ("🌙 Nottambulo", ["sera", "notte", "routine"]),
        ("🔄 Dipende dal giorno", []),
        ("😴 Amo dormire", ["sonno"]),
    ],
    "q_book": [
        ("📚 Un libro", ["libri"]),
        ("🎬 Un film", ["film"]),
        ("📺 Una serie TV", ["serie-tv"]),
        ("Non ricordo… 😅", []),
    ],
    "q_travel": [
        ("🏝️ Isole e mare", ["viaggi", "mare"]),
        ("🗾 Città d'arte", ["viaggi", "arte"]),
        ("🏔️ Montagna e natura", ["viaggi", "montagna", "natura"]),
        ("🚀 Viaggi lunghi nel mondo", ["viaggi"]),
    ],
    "q_laugh": [
        ("😂 Le battute", ["umorismo"]),
        ("🐶 Gli animali buffi", ["umorismo", "animali"]),
        ("🎬 Le commedie", ["umorismo", "film"]),
        ("👥 Gli amici", ["umorismo", "amici"]),
    ],
    "q_sport": [
        ("🏃 Corsa o passeggiate", ["sport", "passeggiate"]),
        ("🧘 Palestra o yoga", ["sport", "yoga"]),
        ("⚽ Sport di squadra", ["sport"]),
        ("😅 Niente per ora", []),
    ],
    "q_season": [
        ("☀️ Estate", ["estate"]),
        ("❄️ Inverno", ["inverno"]),
        ("🌸 Primavera", ["primavera"]),
        ("🍂 Autunno", ["autunno"]),
    ],
    "q_game": [
        ("🎮 Videogiochi", ["giochi", "videogiochi"]),
        ("🎲 Giochi da tavolo", ["giochi", "tavolo"]),
        ("♠️ Carte", ["giochi", "carte"]),
        ("Nessun gioco", []),
    ],
    "q_cook": [
        ("👨‍🍳 Sì, è la mia passione", ["cucina"]),
        ("🍕 Solo piatti semplici", ["cucina", "cibo"]),
        ("🍣 Meglio ordinare", ["cibo", "ristoranti"]),
        ("🍰 Solo i dolci", ["cucina", "dolci"]),
    ],
    "q_dream": [
        ("🚀 Astronauta", ["sogni"]),
        ("🎨 Artista", ["sogni", "arte"]),
        ("🏅 Sportivo", ["sogni", "sport"]),
        ("📚 Non mi ricordo", []),
    ],
    "q_friend": [
        ("💬 Le chiacchierate", ["amicizia"]),
        ("🎉 Le feste insieme", ["amicizia", "feste"]),
        ("🤝 La fiducia", ["amicizia"]),
        ("😂 Il divertimento", ["amicizia", "umorismo"]),
    ],
    "q_weekend": [
        ("🛋️ Relax totale", ["riposo", "tempo_libero"]),
        ("🌳 Natura e passeggiate", ["natura", "passeggiate", "tempo_libero"]),
        ("🎉 Divertimento", ["tempo_libero", "feste"]),
        ("👥 Amici", ["amici", "tempo_libero"]),
    ],
    "q_tech": [
        ("📱 Lo smartphone", ["tecnologia"]),
        ("💻 Il computer", ["tecnologia", "computer"]),
        ("🎧 Cuffie e musica", ["tecnologia", "musica"]),
        ("Niente, vivo offline 😌", []),
    ],
    "q_sweet": [
        ("🍰 Dolce", ["dolci"]),
        ("🧂 Salato", ["salato"]),
        ("😋 Entrambi", ["cibo"]),
        ("🥗 Mangio sano", ["sano"]),
    ],
    "q_emoji": [("😂", ["umorismo", "colori"]), ("❤️", []), ("🌟", ["colori"]), ("🐱", ["animali"])],
    "q_plant": [
        ("🌱 Sì, tante!", ["natura", "piante"]),
        ("🪴 Qualcuna", ["natura", "piante"]),
        ("💀 Le faccio seccare…", []),
        ("Nessuna", []),
    ],
    "q_sound": [
        ("🌊 Il mare", ["natura", "mare"]),
        ("🔥 Il camino", ["natura"]),
        ("🌧️ La pioggia", ["natura"]),
        ("🎵 La musica", ["musica"]),
    ],
    "q_party": [
        ("🎉 Festa con gli amici!", ["feste", "amici"]),
        ("🕯️ Serata tranquilla", ["riposo"]),
        ("🎬 Film e divano", ["film", "casa"]),
        ("Dipende dal giorno", []),
    ],
    "q_learn": [
        ("📖 Lingue", ["lingue"]),
        ("💻 Tecnologia", ["tecnologia"]),
        ("🎨 Arte o cucina", ["arte", "cucina"]),
        ("🔧 Cose pratiche", []),
    ],
}
_QUESTION_IDS = {q[0] for q in QUESTIONS}

# stopwords per l'estrazione di interessi dalle risposte
_STOP = set(
    """che chi cosa come quando dove perché per ma e o di del della dei delle
della un una uno il lo la le i gli al allo alla ai agli dal dalla mi ti si noi voi
loro sono è ha ho hai con senza più molto poco questo questa quello quelli cosa
proprio anche solo già poi adesso sempre mai sì no di sì altra altro""".split()
)


def _extract_topics(text: str, tags):
    """Interessi da una risposta: tag della domanda + parole significative."""
    topics = list(tags)
    for w in re.findall(r"[a-zA-Zàèéìòù']{4,}", (text or "").lower()):
        w = w.strip("'")
        if w and w not in _STOP:
            topics.append(w)
    # dedup preservando l'ordine
    seen, out = set(), []
    for t in topics:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out[:8]


# ───────────────────────────────────────────────────── suggerimenti

_SUGGEST_GENERIC = [
    "Che ne dici di una passeggiata breve? Anche 10 minuti bastano a rinfrescare le idee 🌿",
    "Prova a bere un bicchiere d'acqua e a stiracchiarti: il corpo ti ringrazierà 💧",
    "Scrivi tre cose belle di oggi su un foglio: diventano un tesoro 📝",
    "Metti una canzone che non senti da tempo e riascoltala davvero 🎶",
    "Chiudi gli occhi per un minuto e pensa a un posto in cui stai bene 🧘",
    "Prova una cosa nuova oggi: anche solo una strada diversa per tornare a casa 🛤️",
    "Manda un messaggio a qualcuno che non senti da un po': gli farai piacere 💬",
    "Preparati una bevanda calda e goditela senza fare nient'altro ☕",
    "Riordina una piccola cosa intorno a te: lo spazio chiaro fa mente chiara 🧹",
    "Guarda fuori dalla finestra e cerca tre colori diversi 🎨",
]

_SUGGEST_BY_TOPIC = {
    "musica": [
        "Ascolta un brano di {t}: è il momento giusto per una colonna sonora 🎵",
        "Crea una mini-playlist di 3 canzoni su {t}: la tua playlist del momento 🎧",
    ],
    "mare": ["Sogna l'oceano: metti un video del mare e immagina la brezza 🌊"],
    "montagna": ["Una camminata in salita, anche al parco, fa miracoli ⛰️"],
    "natura": [
        "Fermati a guardare un albero o un fiore per 30 secondi 🌳",
        "Porta la natura sulla scrivania: un rametto, un sasso, un fiore 🌼",
    ],
    "cibo": [
        "Assaggia qualcosa di {t} che non hai mai provato: piccole avventure 🍜",
        "Cucina qualcosa di semplice su {t}: il profumo è metà del piacere 🍳",
    ],
    "cucina": ["Prova una ricetta veloce stasera: anche solo un panino speciale 👨‍🍳"],
    "viaggi": ["Fai un viaggio virtuale su {t}: mappe, foto, un documentario 🗺️"],
    "libri": ["Leggi 5 pagine di un libro: solo 5, poi deciderai tu 📚"],
    "film": ["Rivedi una scena che ti ha emozionato: le emozioni non scadono 🎬"],
    "storie": ["Inventa una micro-storia di due righe: sei più creativo di quanto pensi ✨"],
    "sport": ["Dieci minuti di movimento su {t}: il tuo corpo ama muoversi ⚽"],
    "giochi": ["Un mini-gioco di logica: tiene la mente lucida e allegra 🧩"],
    "animali": ["Se ne hai uno, accarezzalo un minuto tutto tuo 🐾"],
    "umorismo": ["Cerca una battuta su {t}: ridere è un superpotere 😂"],
    "colori": ["Circondati del colore {t} oggi: influenza l'umore più di quanto credi 🎨"],
    "feste": ["Metti musica allegra e fai una micro-festa anche da solo 🎉"],
    "amicizia": ["Pensa a un amico e sorridi: gli arriverà il buonumore 💛"],
    "piante": ["Annaffia una pianta con calma: è una piccola meditazione 🌱"],
    "tecnologia": ["Stacca 20 minuti da una schermata: il mondo fisico ti aspetta 📵"],
    "stagioni": ["Goditi la stagione: {t} ha luci e profumi unici 🍂"],
    "routine": ["Cambia un dettaglio della tua routine: novità in miniatura ☀️"],
    "imparare": ["Dedica 10 minuti a imparare {t}: un mattone al giorno 🧱"],
    "crescita": ["Oggi impara una cosa minuscola: i piccoli passi sono giganti 🐢"],
    "sogni": ["Rileggi un sogno da bambino: chiediti se è ancora vivo 🚀"],
    "riposo": ["Concediti una pausa vera: nessuno schermo, solo respiro 🛋️"],
    "tempo_libero": ["Regalati 15 minuti per {t}: te li sei meritati 🌟"],
}


class Profile:
    """Database locale dell'installazione: unico, incrementale, memorioso."""

    def __init__(self, path: str | None = None, install_id: str | None = None):
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        self.path = path or os.path.join(base, "penny", "profile.json")
        self.data = None
        self.load()
        if install_id and self.data.get("install_id") != install_id:
            self.data["install_id"] = install_id
            self.save()
        if not self.data.get("install_id"):
            self.data["install_id"] = uuid.uuid4().hex[:12]
            self.save()
        elif not os.path.exists(self.path):
            # una nuova installazione va salvata subito: non solo in RAM
            self.save()

    # ─────────────────────────────────────────────────── persistenza

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        except Exception:
            self.data = None
        if not isinstance(self.data, dict):
            now = time.time()
            self.data = {
                "install_id": uuid.uuid4().hex[:12],
                "created": now,
                "pets": {},
                "user": {
                    "interests": {},
                    "answers": [],
                    "questions_asked": [],
                    "suggestions_given": [],
                    "topics_seen": [],
                    "interactions": {"petting": 0, "play": 0, "dance": 0, "chat": 0},
                },
                "next_question_at": now + 75.0,  # prima domanda dopo ~75s
                "question_gap": 75.0,
            }

    def save(self):
        try:
            # abspath gestisce anche un semplice "profilo.json" senza cartella
            directory = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(directory, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass  # il profilo non deve mai far crashare la compagnia

    @property
    def install_id(self) -> str:
        return self.data["install_id"]

    # ─────────────────────────────────────────────────── momenti locali

    def _wellbeing_data(self) -> dict:
        user = self.data.setdefault("user", {})
        user.setdefault("moments", [])
        user.setdefault("wellbeing_prefs", {"family": False, "reminders": False})
        return user

    def add_moment(self, kind: str, text: str = "", mood: str = "") -> dict:
        """Conserva un momento scelto dalla persona, solo in questo file."""
        user = self._wellbeing_data()
        moment = {
            "kind": str(kind)[:24],
            "text": str(text).strip()[:160],
            "mood": str(mood).strip()[:30],
            "at": time.time(),
        }
        user["moments"].append(moment)
        user["moments"] = user["moments"][-60:]
        self.save()
        return moment

    def moments(self) -> list:
        return list(self._wellbeing_data().get("moments", []))

    def delete_moment(self, index: int) -> bool:
        moments = self._wellbeing_data().get("moments", [])
        if 0 <= index < len(moments):
            moments.pop(index)
            self.save()
            return True
        return False

    def wellbeing_pref(self, key: str, default=False):
        return self._wellbeing_data()["wellbeing_prefs"].get(key, default)

    def set_wellbeing_pref(self, key: str, value) -> None:
        self._wellbeing_data()["wellbeing_prefs"][key] = bool(value)
        self.save()

    def erase_local_data(self) -> None:
        """Cancella profilo, ricordi e preferenze con un solo gesto."""
        fresh = {
            "install_id": uuid.uuid4().hex[:12],
            "created": time.time(),
            "pets": {},
            "user": {
                "interests": {},
                "answers": [],
                "questions_asked": [],
                "suggestions_given": [],
                "topics_seen": [],
                "interactions": {"petting": 0, "play": 0, "dance": 0, "chat": 0},
                "moments": [],
                "wellbeing_prefs": {"family": False, "reminders": False},
            },
            "next_question_at": time.time() + 75.0,
            "question_gap": 75.0,
        }
        self.data = fresh
        self.save()

    # ─────────────────────────────────────────────────── nomi dei pet

    def _pet(self, key: str) -> dict:
        return self.data["pets"].setdefault(
            key,
            {
                "name": None,
                "name_history": [],
                "playful": 0.5,
                "affectionate": 0.5,
                "festive": 0.5,
            },
        )

    def pet_name(self, key: str, default: str) -> str:
        return self._pet(key).get("name") or default

    def rename_pet(self, key: str, new_name: str, default: str) -> str:
        new_name = (new_name or "").strip()[:18] or default
        p = self._pet(key)
        if p.get("name") and p["name"] != new_name:
            p["name_history"].append(p["name"])
        p["name"] = new_name
        self.save()
        return new_name

    # ─────────────────────────────────────────────────── personalità

    def axes(self, key: str) -> dict:
        p = self._pet(key)
        return {"playful": p["playful"], "affectionate": p["affectionate"], "festive": p["festive"]}

    def reward(self, key: str, trait: str, amount: float = 0.02):
        """Premia un tratto: il carattere si rafforza con l'uso."""
        p = self._pet(key)
        if trait in ("playful", "affectionate", "festive"):
            p[trait] = round(min(1.0, max(0.0, p[trait] + amount)), 3)
            self.save()

    def interact(self, kind: str):
        self.data["user"]["interactions"][kind] = self.data["user"]["interactions"].get(kind, 0) + 1
        self.save()

    # ─────────────────────────────────────────────────── interessi

    def add_interest(self, topic: str, w: float = 1.0):
        t = (topic or "").strip().lower()[:24]
        if not t:
            return
        interests = self.data["user"]["interests"]
        interests[t] = round(interests.get(t, 0) + w, 2)
        if t not in self.data["user"]["topics_seen"]:
            self.data["user"]["topics_seen"].append(t)
        self.save()

    def top_interests(self, k: int = 6):
        items = sorted(self.data["user"]["interests"].items(), key=lambda kv: -kv[1])
        return [t for t, _ in items[:k]]

    # ─────────────────────────────────────────── domande incrementali

    def question_due(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return now >= self.data.get("next_question_at", 0)

    def _pick_question(self, context: str = ""):
        asked = set(self.data["user"]["questions_asked"])
        pool = [q for q in QUESTIONS if q[0] not in asked]
        if not pool:
            pool = QUESTIONS  # esaurite: si ricomincia (ma molto più avanti)
        # preferenza per il contesto (mattina/sera/festa)
        ctx = (context or "").lower()
        pref = [q for q in pool if any(t in ctx for t in q[2])]
        pick = random.choice(pref or pool)
        return pick[0], pick[1]

    def prepare_question(self, context: str = "", gap_hint: float | None = None):
        """Prepara una domanda annunciabile senza marcarla come già vista.

        Il cervello può così dire «ne ho una pronta» e il menù mostrare
        esattamente quella, anche dopo un riavvio.
        """
        asked = set(self.data["user"]["questions_asked"])
        ready = self.data.get("ready_question")
        if not isinstance(ready, dict) or ready.get("q") in asked:
            qid, text = self._pick_question(context)
            ready = {"q": qid, "text": text}
            self.data["ready_question"] = ready
        if gap_hint is not None:
            self.data["next_question_at"] = time.time() + gap_hint
        self.save()
        return ready["q"], ready["text"]

    def next_question(self, context: str = ""):
        """Prossima domanda non ancora mostrata; usa prima quella annunciata."""
        ready = self.data.get("ready_question")
        asked = set(self.data["user"]["questions_asked"])
        self.data["ready_question"] = None
        if isinstance(ready, dict) and ready.get("q") not in asked:
            self.save()
            return ready["q"], ready["text"]
        return self._pick_question(context)

    def record_question(self, q_id: str, gap_hint: float | None = None):
        self.data["user"]["questions_asked"].append(q_id)
        ready = self.data.get("ready_question")
        if isinstance(ready, dict) and ready.get("q") == q_id:
            self.data["ready_question"] = None
        # la prossima domanda arriva "più tardi": mai subito, mai uguale
        base = gap_hint if gap_hint else random.uniform(60 * 12, 60 * 35)
        self.data["next_question_at"] = time.time() + base
        self.save()

    def schedule_first_demo_question(self, delay: float):
        self.data["next_question_at"] = time.time() + delay
        self.save()

    def record_answer(self, q_id: str, question: str, answer: str, extra_topics=()):
        topics = _extract_topics(answer, [t for q in QUESTIONS if q[0] == q_id for t in q[2]])
        for t in extra_topics:
            if t and t not in topics:
                topics.append(t)
        self.data["user"]["answers"].append(
            {
                "q": q_id,
                "question": question,
                "answer": (answer or "")[:220],
                "topics": topics,
                "ts": time.time(),
            }
        )
        for t in topics:
            self.add_interest(t, 1.0)
        self.save()
        return topics

    # ── opzioni CLICCABILI per il menù Addestramento ──────────────────
    def question_options(self, q_id: str) -> list:
        """Ritorna [{"label":…, "topics":[…]}] per la domanda, se previste."""
        return [{"label": lab, "topics": list(tps)} for lab, tps in QUESTION_OPTIONS.get(q_id, [])]

    def pending_question(self):
        return self.data.get("pending")

    def set_pending(self, q_id: str, text: str, key: str = ""):
        self.data["pending"] = {"q": q_id, "text": text, "key": key, "ts": time.time()}
        self.save()

    def clear_pending(self):
        self.data["pending"] = None
        self.save()

    # ─────────────────────────────────────────── suggerimenti (no reps)

    def suggestion(self, now: float | None = None) -> str:
        """Suggerimento personalizzato MAI ripetuto: interessi + storia."""
        given = set(self.data["user"]["suggestions_given"])
        hour = time.localtime(now or time.time()).tm_hour
        cands = []
        interests = self.data["user"]["interests"]
        # 1) template legati agli interessi più forti
        for topic, score in sorted(interests.items(), key=lambda kv: -kv[1])[:8]:
            for tpl in _SUGGEST_BY_TOPIC.get(topic, []):
                cands.append(tpl.replace("{t}", topic))
        # 2) base generale
        cands.extend(_SUGGEST_GENERIC)
        # 3) variazioni orarie (mattina/sera) → ancora meno ripetizioni
        if 6 <= hour < 11:
            cands.append("Buongiorno! Inizia con un respiro profondo e un sorriso 🌅")
        elif 18 <= hour < 23:
            cands.append("Stasera concediti il lusso di rallentare 🌙")
        fresh = [c for c in cands if c not in given]
        if not fresh:
            # pool esaurito: varia con gli interessi più recenti
            t = random.choice(list(interests) or ["la vita"])
            fresh = [f"Ehi, riproviamo: cosa ne pensi di dedicare del tempo a {t} oggi? 🌟"]
        text = random.choice(fresh)
        self.data["user"]["suggestions_given"].append(text)
        self.save()
        return text

    # ─────────────────────────────────────────── prompt per l'AI

    def chat_persona(self, key: str) -> str:
        """Contesto sicuro per la chat online: solo identità del personaggio.

        Interessi, risposte e argomenti appresi restano locali e non devono
        finire nel prompt inviato a duck.ai.
        """
        name = self._pet(key).get("name")
        return f"Ti chiami {name}: presentati con questo nome." if name else ""

    def persona_extra(self, key: str) -> str:
        """Anteprima locale del profilo (non usarla come prompt esterno)."""
        name = self._pet(key).get("name")
        ax = self.axes(key)
        traits = []
        if ax["playful"] > 0.62:
            traits.append("molto giocherellone")
        if ax["affectionate"] > 0.62:
            traits.append("molto affettuoso")
        if ax["festive"] > 0.62:
            traits.append("molto festoso")
        interests = self.top_interests(6)
        seen = self.data["user"]["topics_seen"][-10:]
        parts = []
        if name:
            parts.append(f"Ti chiami {name}: presentati SEMPRE con questo nome.")
        if traits:
            parts.append("Sei " + ", ".join(traits) + ".")
        if interests:
            parts.append(
                "Interessi noti dell'utente: "
                + ", ".join(t.replace("_", " ") for t in interests)
                + "."
            )
        if seen:
            parts.append(
                "Argomenti già discussi (NON ripeterli): "
                + ", ".join(t.replace("_", " ") for t in seen)
                + "."
            )
        answers = self.data["user"]["answers"][-3:]
        if answers:
            last = "; ".join(f"{a['answer'][:60]}" for a in answers)
            parts.append(f"Ultime risposte dell'utente: {last}.")
        parts.append("Proponi sempre idee NUOVE e coerenti con questi interessi.")
        return " ".join(parts)

    # ─────────────────────────────────────────── anteprima per la demo

    def snapshot(self) -> dict:
        u = self.data["user"]
        return {
            "install_id": self.install_id,
            "created": self.data["created"],
            "pets": {
                k: {
                    "name": v.get("name"),
                    "name_history": v.get("name_history", []),
                    **self.axes(k),
                }
                for k, v in self.data["pets"].items()
            },
            "interests": dict(sorted(u["interests"].items(), key=lambda kv: -kv[1])),
            "answers_count": len(u["answers"]),
            "questions_asked": list(u["questions_asked"]),
            "suggestions_count": len(u["suggestions_given"]),
            "interactions": dict(u["interactions"]),
        }
