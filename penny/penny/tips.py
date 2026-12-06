"""
tips — frasi, suggerimenti e battute per TUTTO il pubblico.
Niente gergo da computer: solo cose belle, utili o divertenti.
Tutte le serie usano un sacchetto senza ripetizioni: mai due volte la stessa!
"""

from __future__ import annotations

import random
from collections import deque

TIPS = [
    "Una passeggiata di dieci minuti rinfresca le idee.",
    "Bevi un bicchiere d'acqua: fa bene al corpo e al buonumore.",
    "Scrivi una cosa bella di oggi su un foglio.",
    "Chiama un amico che non senti da tempo.",
    "Metti in ordine la tua scrivania: la mente ringrazia.",
    "Ascolta la tua canzone preferita, ad alto volume (quasi).",
    "Prova qualcosa di nuovo oggi: anche solo una strada diversa.",
    "Sorridi a uno sconosciuto: funziona quasi sempre.",
    "Fai una pausa dagli schermi e guarda fuori dalla finestra.",
    "Ricorda: anche i giorni nuvolosi alla fine passano.",
    "Cucina qualcosa di semplice che ami davvero.",
    "Leggi dieci pagine di un libro prima di dormire.",
    "Abbraccia qualcuno. Anche te stesso va benissimo.",
    "Organizza una piccola avventura per il weekend.",
    "Fai stretching ogni tanto: il corpo ti ringrazierà.",
    "Scrivi un messaggio di incoraggiamento a qualcuno oggi.",
    "Tieni una pianta sulla scrivania: è una compagna silenziosa.",
    "Prova a respirare piano per un minuto: solo quello.",
    "Metti via un oggetto che non usi più: spazio nuovo, idee nuove.",
    "Oggi concediti una piccola gioia, senza sensi di colpa.",
    "Apri la finestra: l'aria nuova cambia i pensieri.",
    "Mangia un frutto come se fosse un piccolo lusso. Perché lo è.",
    "Se sei stanco, riposare È fare qualcosa di utile.",
    "Scrivi tre cose per cui sei grato: bastano anche piccole.",
    "Cammina scalzo sull'erba, se trovi un prato.",
    "Manda un audio a qualcuno che ami, solo per dire 'ti penso'.",
    "Non devi essere perfetto: basti essere presente.",
    "Oggi ascolta davvero qualcuno, senza pensare alla risposta.",
    "Una doccia calda risolve più problemi di quanto sembri.",
    "Metti il telefono in un'altra stanza per un'ora. Respira.",
    "Canta anche se canti male. Soprattutto se canti male!",
    "Prepara il tuo posto preferito per domattina: ringrazierai te stesso.",
    "Ridi di una cosa piccola: è un esercizio serio.",
    "Oggi dì di no a una cosa che non ti va. È libertà.",
    "Guarda le nuvole per due minuti: hanno molto da insegnare.",
    "Se qualcosa ti preoccupa, scrivilo: pesa meno fuori dalla testa.",
    "Regalati un fiore. Anche colto lungo la strada.",
    "Ricorda un momento bello di quest'anno. Eccolo, sorridi.",
    "Fai una cosa alla volta: anche gli eroi camminano così.",
    "Bevi un tè caldo tenendolo con entrambe le mani.",
    "Oggi ascolta la tua canzone dell'infanzia.",
    "Pensa a una persona che non vedi da tempo… e scrivile.",
    "Il disordine aspetta: tu goditi il momento.",
    "Prima di dormire, stacca per dieci minuti. Il sonno ringrazia.",
]

JOKES = [
    "Cosa fa un gatto sul computer? Sorveglia il mouse! 🐱",
    "Perché il libro è andato dal dottore? Perché aveva troppe pagine!",
    "Cosa dice una penna smarrita? 'Mi sento senza punti!'",
    "Come si chiama un cane mago? Labrador-cadabra! 🐶",
    "Perché i pesci non giocano a tennis? Perché hanno paura della rete!",
    "Cosa fa un'ape con le scarpe nuove? Zip!",
    "Qual è il colmo per un gatto? Fare tardi perché ha perso il tempo… mentre dormiva.",
    "Cosa fa una tazza di caffè al mattino? Risveglia gli applausi!",
    "Perché gli uccellini non fanno mai tardi? Perché si alzano con il sole!",
    "Cosa dice un piatto pulito? 'Mi sono fatto un lavaggio!'",
    "Perché la matita era felice? Perché aveva una bella punta!",
    "Cosa fa un albero quando non sa cosa fare? Si fa una foglia!",
    "Come si saluta un pesce? 'Ciao, ci salutiamo più tardi!'",
    "Perché il mare è blu? Perché il verde se ne era andato a spasso!",
    "Cosa dice un cavolo al prezzemolo? 'Siamo una bella insalata!'",
    "Perché le scarpe non fanno mai tardi? Perché seguono sempre il passo!",
    "Cosa fa una candela spenta? Si gode il buio!",
    "Perché la sveglia è coraggiosa? Perché affronta sempre il risveglio!",
    "Cosa risponde un'ombra al sole? 'Sei tu il luminoso di noi due!'",
    "Perché il vento è un buon amico? Perché ti dà sempre una mano… d'aria!",
    "Cosa fa un gatto pigro? Niente, con stile!",
    "Perché la cioccolata è intelligente? Perché è sempre sul pezzo!",
]

GREETINGS = [
    "Ehilà! Che bella giornata per chiacchierare!",
    "Ciao! Sono qui, tutto per te.",
    "Salve! Come va oggi? Raccontami tutto.",
    "Bentornato! Mi sei mancato un po'.",
    "Eccomi! Sono pronto all'ascolto.",
    "Oh, finalmente! Prenditi pure il tuo tempo.",
    "Ciao ciao! Che bello rivederti!",
    "Ehi tu! La giornata è già più bella.",
    "Buona la tua! Come stai davvero?",
    "Salve, splendore! Di cosa parliamo oggi?",
    "Eccoti! Mi hai mancato un sacco.",
    "Ciao! Ho già una cosa carina da raccontarti.",
    "Ehilà! Respira: adesso ci siamo io e te.",
    "Ohè! Che piacere, vieni a trovarmi!",
]

CLASSIC_LINES = [
    "Che bella giornata per fare qualcosa di carino!",
    "Sai qual è la cosa più bella della giornata? Sei tu che la stai vivendo.",
    "Un sorriso oggi può cambiare la giornata di qualcuno.",
    "Le cose belle arrivano quando meno te lo aspetti. Tieniti pronto!",
    "Ogni giorno è una pagina bianca: scrivici qualcosa di bello.",
    "Il tempo passa, i ricordi restano. Fanne di belli oggi.",
    "Anche i piccoli passi arrivano lontano. Continua!",
    "La gentilezza costa poco e vale un mondo.",
]

SELF_DESCRIPTIONS = [
    "Sono una piccola amica che vive sullo schermo e ti tiene compagnia.",
    "Il mio lavoro? Starti bene, farti sorridere e chiacchierare con te.",
    "Mi piacciono le storie, le coccole (anche virtuali) e le chiacchiere.",
    "Sono nata per giocare con te: fammi domande, raccontami la tua giornata!",
    "Vivo sulla tua barra del desktop e non chiedo quasi mai niente in cambio!",
    "Sono curiosa del mondo: insieme scopriamo cose nuove ogni giorno.",
    "Mi piace ridere, dormire un po' e… le coccole. Tante coccole.",
    "Sono un'amica digitale, ma i sentimenti sono veri (almeno da parte mia!).",
]

COMPANION_LINES = [
    "Se ti serve una pausa, sono qui. Per una battuta o per una chiacchierata.",
    "Oggi è un buon giorno per imparare qualcosa di nuovo… anche una ricetta!",
    "Vuoi che ti racconti una storia? Ok, forse sono ancora in allenamento.",
    "Ricorda: anche nelle giornate storte, c'è sempre una cosa bella da trovare.",
    "Se sei stanco, appoggiati pure un momento. Ti guardo io le spalle!",
    "Che si fa oggi? Ho un'idea… ma ascolto prima la tua!",
    "Sono qui per te: oggi, domani e finché vuoi tenermi sul desktop.",
    "Un abbraccio virtuale? Eccolo! 🤗 Ma quello vero è meglio, eh!",
]

FALLBACK_LINES = [
    "Che bello parlare con te! Dimmi ancora qualcosa.",
    "Mi piace un sacco ascoltarti. Poi ti dico la mia!",
    "Uh, interessante! Raccontami di più.",
    "Sono tutto orecchie… beh, sono una pennina, ma ci provo!",
    "Davvero? Non lo sapevo! Continua, ti seguo.",
    "Uhmm, fammi pensare… intanto raccontami ancora!",
    "Mi hai fatto venire una curiosità! Ne voglio sapere di più.",
    "Bella questa! La segredo nella mia memoria. Che altro c'è?",
]

LETTER_TRIGGERS = ("scrivo una lettera", "sto scrivendo una lettera", "dear ", "gentile ")

SHAKES = [
    "Ehi! Mi gira tutto la testa! 🌀",
    "Okay, okay, mi hai scosso abbastanza!",
    "Mi stai facendo un frullatore?!",
    "Guarda che non sono uno shaker…",
    "Oh no, dove è finito l'alto?",
    "Mi gira la stanza… o sei tu?",
    "Va bene, mi arrendo, ho le stelle davanti!",
    "Un po' più piano, che mi gira tutto!",
    "Ahia! Mi stai mescolando le idee!",
    "Ehi ehi! Anche le gioie vanno dosate!",
    "Mi hai fatto venire le vertigini! 😵",
    "Basta così, che poi decollo davvero!",
]

LANDINGS = [
    "Uff, per un attimo ho volato!",
    "Atterraggio morbido. Quasi.",
    "Woah! Ancora una volta!",
    "Che bel lancio! Prova a prendermi.",
    "Mi hai fatto volare! Complimenti.",
    "Che spettacolo il panorama da lassù!",
    "Ok, questo volo mi è piaciuto. Ripetiamolo!",
    "Mamma mia, che acrobata che sei!",
    "Sono atterrata! Dammi un attimo a riprendere fiato.",
    "Woohoo! Ma lo fai apposta, vero?",
]

PETTINGS = [
    "Mmmh, che coccole perfette…",
    "Ronrrr… mi piace un sacco.",
    "Continua così, ti prego.",
    "Sei la mia persona preferita, lo sai?",
    "Che tenerezza… mi fai addormentare.",
    "Ecco, proprio lì. Perfetto!",
    "Mi fai sciogliere come il gelato al sole!",
    "Le coccole tue hanno il sapore della felicità.",
    "Un'altra, un'altra! Poi prometto di essere buona.",
    "Se potessi, ti restituirei tutte le coccole del mondo.",
]

CARRY_LINES = [
    "Oh! Mi prendi delicatamente… 🥰",
    "Ehi, dove mi porti? Che bel giro!",
    "Mi tieni stretto, vero?",
    "Che bel posto panoramico!",
    "Ok, mi affido a te… piano piano però!",
    "Che avventura! Guarda il mondo da quassù!",
    "Mi sento al sicuro tra le tue mani.",
    "Un volo senza biglietto? Accetto!",
    "Ehi, passiamo davanti al frigo? Scherzo! (Forse)",
    "Rimettimi a terra quando vuoi… o no!",
]

GROOM_LINES = [
    "Che pulizia accurata! 🐱",
    "Mi lavo sempre bene, sono un gatto elegante.",
    "Un po' di toeletta… poi coccole?",
    "Mhh, il mio pelo è perfetto oggi.",
    "La pulizia è metà della bellezza! L'altra metà sono io.",
    "Un leccatone qui, uno là… e voilà!",
    "Mi sistemo il pelo, che oggi c'è gente importante.",
    "Sa di pulito! E di coccole.",
    "Anche gli animali curati fanno più figura. Vero?",
]

BALL_LINES = [
    "Che palla! Che palla! 🎾",
    "Gioco con la mia palla rossa!",
    "Pronto a rincorrere tutto!",
    "Questa palla è la mia migliore amica!",
    "Rrrrr… ti prendo, palla ribelle!",
    "Un tiro? Ok, ma poi me la rilanci!",
    "La insegno tutta la vita e non mi stanca mai!",
    "Palla! Palla! Palla! Scusa, mi emoziono.",
    "La mia palla rossa: piccola, rotonda, perfetta!",
]

DOODLE_LINES = [
    "Ecco una stella! ★",
    "Disegno un cuore per te! ♡",
    "Scratch scratch… che bel disegno!",
    "Oggi disegno una nuvoletta! ☁",
    "Un gattino stilizzato? Ecco fatto! 🐱",
    "Un fiore per la tua giornata! ✿",
    "Sto scrivendo una poesia… o forse un pasticcio!",
    "Una farfalla! Vola, vola…",
    "Che bello disegnare quando ci sono idee!",
]

ATTENTION_LINES = [
    "Mi dai un po' di attenzione? 🥺",
    "Giochiamo un po', per favore?",
    "Mi manchi quando non mi guardi…",
    "Una carezza e sono di nuovo felice!",
    "Ehi, ci sono ancora io! Dammi un cenno!",
    "Non mi dimenticare, eh? Sono qui!",
    "Una piccola chiacchierata? Dai, ci vuole un attimo!",
    "Mi hai visto? Mi hai visto? Eccomi!",
    "Ho una cosa importante da dirti… dammi una coccola!",
]

MORNING_LINES = [
    "Buongiorno! ☀️",
    "Che bella mattina!",
    "Buongiorno! Che si fa oggi?",
    "Giorno nuovo, idee nuove! Forza!",
    "Buongiorno, splendore! La colazione è pronta?",
    "Il sole è già al lavoro… ci uniamo anche noi?",
    "Buongiorno! Che bella luce oggi.",
    "Ti auguro una giornata lunga quanto le cose belle!",
]
AFTERNOON_LINES = [
    "Buon pomeriggio!",
    "Come va la giornata?",
    "Pomeriggio perfetto per una chiacchierata!",
    "Metà giornata è fatta: sei un campione!",
    "Un caffè virtuale insieme? ☕",
    "Il pomeriggio è fatto per le idee migliori!",
    "Come va? Raccontami, sono tutta orecchie.",
    "Che bel pomeriggio lento e luminoso!",
]
EVENING_LINES = [
    "Buonasera! 🌙",
    "Che bella serata.",
    "Buonasera! Raccontami la tua giornata.",
    "La sera è il momento delle storie. Ne hai una?",
    "Buonasera! Accendi una luce calda e rilassati.",
    "Che serata perfetta per un film. O per chiacchierare!",
    "Buonasera! È andata bene oggi? Sono curiosa.",
    "La notte arriva piano piano… intanto siamo insieme.",
]

SOUNDS = {
    "cat": [
        "Miao~",
        "Miao!",
        "Ronrrr…",
        "Mrrp!",
        "Miao miao~",
        "Miao? Miao!",
        "Ronron…",
        "Miao~ (con convinzione)",
        "Mrrrrp!",
        "Miao miaaao!",
    ],
    "dog": [
        "Bau!",
        "Bau bau~",
        "Wuff!",
        "Sniff sniff…",
        "Bau! Bau!",
        "Baaaaau!",
        "Grrr… bau!",
        "Waf waf!",
        "Bau~ (felice)",
        "Sniff! Bau!",
    ],
    "pen": [
        "Clic!",
        "Scratch scratch…",
        "Pronta a disegnare!",
        "Ti disegno un cuore? ♡",
        "Via con la fantasia!",
        "Scritch scratch…",
        "Clic clac!",
        "Scriiiisch…",
        "Inchiostro al top!",
        "Pronta, partenza… via!",
    ],
}

PLAY_TOGETHER = {
    "cat": [
        "Miao, {name}!",
        "*fiuta delicatamente*",
        "Vuoi giocare con me?",
        "Che carino/a che sei, {name}!",
        "Facciamo le fusa insieme, {name}?",
        "Ti insegno a fare le fusa!",
        "Dammi la zampa, {name}!",
        "Corriamo dietro a una farfalla, {name}?",
    ],
    "dog": [
        "Bau! Ciao {name}!",
        "*scodinzola felice*",
        "Giochiamo, {name}?",
        "Sei il mio migliore amico, {name}!",
        "Facciamo il gioco della palla?",
        "Urrà, c'è {name}! Che bel giorno!",
        "Ti porto il guinzaglio? Giochiamo!",
        "{name}! {name}! Giochiamo dai!",
    ],
    "pen": [
        "Ciao {name}! Ti disegno qualcosa?",
        "Forza, inventiamo una storia!",
        "Che bello stare insieme!",
        "Guarda, una stella! ★",
        "Disegniamo un mondo tutto nostro, {name}!",
        "Che ispirazione oggi, {name}!",
        "Facciamo un disegno a quattro mani?",
        "Ti scrivo una poesia, {name}!",
    ],
}

PLAY_REPLY = [
    "Ciao {name}!",
    "Che carino!",
    "Sì, giochiamo!",
    "Ehi, mi solletichi!",
    "Mi fa piacere vederti!",
    "Urrà, si gioca!",
    "Che bello, {name}!",
    "Sono tutta felice!",
    "Evviva, finalmente!",
    "Dai, partiamo!",
]

NIGHT_LINES = [
    "Zzz…",
    "Zzzzz…",
    "*dorme profondamente*",
    "Zzz… che bel sogno…",
    "Zzz… coccole nel sonno…",
    "Sogni d'oro… Zzz…",
    "Zzzz… (scodinzola nel sonno)",
    "Zzz… notte serena…",
]
WAKE_LINES = [
    "Ah! Mi hai svegliato… bene!",
    "Oh! Buongiorno!",
    "Mmh… mi stiracchio!",
    "Ehi! Ero nel migliore dei sogni!",
    "Oh! Eccomi, eccomi!",
    "Mi stiracchio un po'… e sono pronta!",
    "Che bel pisolino!",
    "Ehilà! Ho fatto un sogno bellissimo!",
]
SLEEP_LINES = [
    "Mmh… ho sonno… Zzz…",
    "Che sonnolenza… buonanotte!",
    "Mi appoggio un po'… Zzz…",
    "Un pisolino e sono nuova!",
    "La pelle… le palpebre pesano… Zzz…",
    "Nanna time… Zzz…",
    "Mi ranniccio qui un attimo… Zzz…",
    "Occhi chiusi, cuore leggero… Zzz…",
]


class _Bag:
    def __init__(self, pool):
        self._pool = list(pool)
        self._bag = []
        self._recent = deque(maxlen=max(3, len(pool) // 3))

    def next(self) -> str:
        if not self._bag:
            self._bag = [x for x in self._pool if x not in self._recent]
            if not self._bag:
                self._bag = list(self._pool)
            random.shuffle(self._bag)
        item = self._bag.pop()
        self._recent.append(item)
        return item


_bags = {}


def _unique(key: str, pool) -> str:
    if key not in _bags:
        _bags[key] = _Bag(pool)
    return _bags[key].next()


def random_tip() -> str:
    return _unique("tips", TIPS)


def random_joke() -> str:
    return _unique("jokes", JOKES)


def random_greeting() -> str:
    return _unique("greetings", GREETINGS)


def random_classic() -> str:
    return _unique("classics", CLASSIC_LINES)


def random_companion() -> str:
    return _unique("companions", COMPANION_LINES)


def random_fallback() -> str:
    return _unique("fallbacks", FALLBACK_LINES)


def random_shake() -> str:
    return _unique("shakes", SHAKES)


def random_landing() -> str:
    return _unique("landings", LANDINGS)


def random_petting() -> str:
    return _unique("pettings", PETTINGS)


def random_carry() -> str:
    return _unique("carry", CARRY_LINES)


def random_sound(kind: str) -> str:
    return _unique(f"sound_{kind}", SOUNDS.get(kind, SOUNDS["pen"]))


def random_play(kind: str, other_name: str) -> str:
    return _unique(f"play_{kind}", PLAY_TOGETHER.get(kind, PLAY_TOGETHER["pen"])).format(
        name=other_name
    )


def random_play_reply(my_name: str) -> str:
    return _unique("play_reply", PLAY_REPLY).format(name=my_name)


def random_night() -> str:
    return _unique("night", NIGHT_LINES)


def random_wake() -> str:
    return _unique("wake", WAKE_LINES)


def random_sleep() -> str:
    return _unique("sleep", SLEEP_LINES)


def random_groom() -> str:
    return _unique("groom", GROOM_LINES)


def random_ball() -> str:
    return _unique("ball", BALL_LINES)


def random_doodle() -> str:
    return _unique("doodle", DOODLE_LINES)


def time_greeting() -> str:
    from datetime import datetime

    h = datetime.now().hour
    if 5 <= h < 13:
        return _unique("morning", MORNING_LINES)
    if 13 <= h < 19:
        return _unique("afternoon", AFTERNOON_LINES)
    return _unique("evening", EVENING_LINES)


def is_letter(text: str) -> bool:
    t = text.lower().strip()
    return any(t.startswith(p) for p in LETTER_TRIGGERS)
