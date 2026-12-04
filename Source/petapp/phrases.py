"""Alle Sprüche des Pets (ohne Qt, leicht erweiterbar)."""
import random
import re
from datetime import date

LINES = {
    "random": [
        "Ich bin ein Pixelwesen mit großen Träumen.",
        "Hast du schon etwas getrunken? Wasser zählt!",
        "Ich beobachte deinen Bildschirm. Nur ein bisschen.",
        "Kleiner Tipp: Strg+S rettet Leben.",
        "Wusstest du? Ich kann auch springen!",
        "Ich habe Hunger auf Bits und Bytes.",
        "Mir ist langweilig… dir auch?",
        "Ich übe gerade Moonwalk. Klappt noch nicht.",
        "Psst. Ich habe etwas gehört.",
        "Dein Desktop braucht mal wieder Aufräumen.",
        "Heute schon gelächelt?",
        "Ich bin offiziell dein Lieblings-Pixel.",
        "Soll ich dir einen Kaffee holen? Ach nein, keine Hände.",
    ],
    "jokes": [
        "Warum können Geister so schlecht lügen? Man sieht durch sie hindurch.",
        "Was sagt ein Bit zum anderen? Wir sind ein starkes Byte!",
        "Warum mögen Programmierer die Natur nicht? Zu viele Bugs.",
        "Wie nennt man einen Bären ohne Zähne? Gummibär.",
        "Treffen sich zwei Magnete. Sagt der eine: Was soll ich heute nur anziehen?",
        "Was macht ein Pirat am Computer? Er drückt die Enter-Taste.",
        "Ich habe einen Witz über UDP… aber du bekommst ihn vielleicht nicht.",
        "Es gibt 10 Arten von Menschen: die, die Binär verstehen, und die anderen.",
        "Was ist grün und klopft an die Tür? Ein Klopfsalat.",
    ],
    "facts": [
        "Wusstest du? Honig wird nie schlecht.",
        "Oktopusse haben drei Herzen.",
        "Bananen sind botanisch gesehen Beeren.",
        "Ein Tag auf der Venus dauert länger als ein Jahr dort.",
        "Delfine geben sich gegenseitig Namen.",
        "Der Eiffelturm wird im Sommer ein paar Zentimeter höher.",
        "Ein Blitz ist heißer als die Oberfläche der Sonne.",
    ],
    "break": [
        "Zeit für eine kleine Pause! Streck dich mal.",
        "Trink was und schau kurz aus dem Fenster.",
        "Augen entspannen: 20 Sekunden in die Ferne schauen.",
        "Aufstehen, strecken, atmen. Ich warte hier.",
    ],
    "stumble": ["Huch!", "Hoppla!", "Wer hat da den Pixel hingelegt?", "Das war Absicht!",
                "Ich habe nur den Boden getestet.", "Autsch… niemand hat's gesehen, oder?"],
    "hop": ["Hui!", "Hopp!", "Wheee!", "Boing!"],
    "jump_up": ["Und hoch!", "Auf zum nächsten Bildschirm!", "Hepp!", "Klettern ist mein Hobby."],
    "fall_down": ["Aaaah!", "Geronimooo!", "Das war tiefer als gedacht!", "Runter geht's!"],
    "hop_down": ["Ich spring mal runter.", "Eins, zwei, drei… hui!"],
    "hard_land": ["Autsch! Das tat weh.", "Aua… Bildschirmkante unterschätzt.", "Landung nicht ganz perfekt."],
    "grab": ["Hilfe, ich fliege!", "Lass mich runter!", "Wohin geht die Reise?", "Ich habe Höhenangst!"],
    "thrown": ["Wiiiie!", "Das war ein Wurf!", "Ich kann fliegen!"],
    "click": ["Hey, das kitzelt!", "Ja bitte?", "Du hast mich geweckt!", "Brauchst du was?", "Hihi."],
    "outfit_start": ["Ich zieh mich kurz um…", "Moment, Outfit-Wechsel!", "Ich brauche was Neues zum Anziehen."],
    "outfit_dressing": ["*raschel raschel*", "*umzieh*"],
    "outfit_done": ["Tada! Wie sehe ich aus?", "Neues Outfit, neues Ich!", "Na, steht mir das?"],
    "sleepy": ["Zzz…", "Ich mach mal ein Nickerchen. Zzz…", "*gähn*"],
    "wake": ["Hmm? Bin wach!", "Wer stört?"],
    "night": ["Es ist schon spät. Solltest du nicht schlafen?",
              "Mitternachtsprojekt? Vergiss das Schlafen nicht."],
    "dog": ["Wuff!", "Wau wau!", "*hechel*", "Wuff! Ball?"],
    "cat": ["Miau.", "Mrrrr…", "Miau? Futter?", "*schnurr*"],
    "friend_grab": ["Hey!", "Lass los!", "Huch!"],
    "tag_start": ["Fangen! Du bist es!", "Fangen! Wer ist dran?"],
    "tag_tagged": ["Gefangen!", "Hab dich!", "Jetzt bist du dran!"],
    "tag_end": ["Puh, ich kann nicht mehr!", "Gutes Spiel!", "Pause! Ich brauche Luft."],
    "football_start": ["Wer will kicken?", "Fußball! Los geht's!"],
    "football_goal": ["Tooor!", "Was ein Schuss!", "Und der Ball ist drin!"],
    "football_end": ["Gutes Spiel, Leute!", "Das war knapp!"],
    "no_friends": ["Ich habe niemanden zum Spielen. Hol dir in den Einstellungen einen Freund oder den Hund!"],
}

DIALOGS = [
    ["Na, was geht?", "Alles gut, und bei dir?", "Auch gut. Schönes Wetter für Pixel."],
    ["Hast du schon den Bildschirmrand gesehen?", "Ja, der ist ziemlich steil!", "Ich bin gestern fast runtergefallen."],
    ["Wollen wir gleich Fangen spielen?", "Immer! Aber du bist zuerst dran.", "Abgemacht!"],
    ["Hast du Hunger?", "Auf Bits und Bytes? Immer.", "Dann los zur Tastatur!"],
    ["Ich habe heute einen Käfer entdeckt.", "Im Code oder echt?", "Im Code. Der ist riesig."],
    ["Weißt du, wo der Mauszeiger hin ist?", "Der jagt mich schon den ganzen Tag.", "Hinterlistig."],
]

FRIEND_NAMES = ["Momo", "Kiko", "Luna", "Piko", "Nuri", "Tilo"]


def pick(cat):
    return random.choice(LINES[cat])


def strip_tags(html):
    text = re.sub(r"<br\s*/?>", "\n", html)
    text = re.sub(r"<[^>]+>", "", text)
    return text.replace("&nbsp;", " ").replace("●", "").strip()


def time_phrase(now):
    if now.minute == 0:
        return f"Es ist {now.hour} Uhr."
    return f"Es ist {now.hour} Uhr {now.minute}."


def greeting(now, name):
    h = now.hour
    if 5 <= h < 11:
        return f"Guten Morgen, {name}!"
    if 11 <= h < 17:
        return f"Hallo {name}!"
    if 17 <= h < 22:
        return f"Guten Abend, {name}!"
    return f"Noch wach, {name}?"


def special_day(today=None):
    d = today or date.today()
    if d.month == 12 and d.day < 24:
        return f"Noch {24 - d.day} Tage bis Heiligabend!"
    if d.month == 12 and d.day == 24:
        return "Frohe Weihnachten!"
    if d.month == 12 and d.day == 31:
        return "Heute ist Silvester!"
    if d.month == 1 and d.day == 1:
        return "Frohes neues Jahr!"
    return {0: "Montag… Kaffee?", 4: "Endlich Freitag!",
            5: "Wochenende! Warum arbeitest du?", 6: "Sonntag. Sofa-Zeit?"}.get(d.weekday())
