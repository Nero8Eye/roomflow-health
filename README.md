# RoomFlow Health

Gesundheits- und Raumklima-Überwachung für Home Assistant: Jeder Raum bekommt einen Raumtyp, seine Sensoren werden nach
diesem Typ bewertet, Abweichungen und ausgefallene Sensoren erscheinen in einer eigenen Dashboard-Karte, und bei kritischen
Werten löst die Integration Benachrichtigungen, Ansagen auf Smartspeakern oder Skripte aus.

Gedacht als Schwester von RoomFlow Light: gleiche Idee (Räume = Bereiche von Home Assistant), gleicher Aufbau.

## Installation

### Über HACS (empfohlen)

1. HACS → oben rechts Menü → **Benutzerdefinierte Repositories**.
2. Repository-URL `https://github.com/Nero8Eye/roomflow-health` eintragen, Kategorie **Integration**.
3. **RoomFlow Health** installieren und Home Assistant neu starten.
4. Einstellungen → Geräte & Dienste → Integration hinzufügen → **RoomFlow Health**.

### Manuell

Ordner `custom_components/roomflow_health` nach `/config/custom_components/roomflow_health` kopieren, Home Assistant neu
starten und weiter wie oben ab Schritt 4.

Voraussetzung: Home Assistant 2025.3 oder neuer.

## Einrichten

Nach dem Hinzufügen der Integration erscheint in der Seitenleiste (nur für Administratoren) der Eintrag **RoomFlow Health**.
Dort wird alles eingestellt; Änderungen gelten nach **Speichern** sofort, ohne Neuladen.

1. **Räume**: Alle Bereiche von Home Assistant stehen nach Etage gruppiert in der Liste. Häkchen setzen aktiviert den Raum
   und schlägt Raumtyp (aus dem Bereichsnamen), Sensoren und Lautsprecher (aus den Entitäten des Bereichs, auch über das
   Gerät) vor. Aufklappen zeigt Raumtyp, «Gehört zur Wohnung», Alarme, ein Auswahlfeld pro Wert mit dem aktuellen Messwert
   sowie die Lautsprecher. **Automatisch zuordnen** füllt leere Felder, **Neu erkennen** überschreibt. Der Knopf oben
   aktiviert alle Räume mit mindestens zwei erkannten Sensoren auf einmal.
2. **Raumtypen**: Zeigt die mitgelieferten Grenzwerte jedes Typs. Änderungen überschreiben den Standard (markiert als
   «angepasst», **Standard** setzt zurück). Mit **Neuer Raumtyp** legst du eigene Typen an (Grenzen werden von einem
   bestehenden Typ kopiert), benennst sie um oder löschst sie; Räume mit einem gelöschten Typ werden «Sonstiger Raum».
3. **Allgemein & Alarme**: Wohnungsname, Stillzeit der Sensoren, Ziele (Benachrichtigungsdienste, Lautsprecher, TTS, Ton,
   Skripte), Regeln pro Stufe, Entwarnung, Ruhezeiten und Testknöpfe.
4. Dashboard bearbeiten → Karte hinzufügen → **RoomFlow Health**. Die Karte wird automatisch geladen; eine Ressource muss
   nicht eingetragen werden. In YAML: `type: custom:roomflow-health-card`.

Die Konfiguration liegt in `/config/.storage/roomflow_health.config`. Entitäten entstehen pro aktiviertem Raum; deaktivierte Räume
verlieren ihre Entitäten.

## Räume, Wohnung und Raumtypen

- Ein Raum ist ein Bereich (Area) von Home Assistant. Jeder Bereich kann nur einmal verwendet werden.
- **Gehört zur Wohnung**: Nur diese Räume zählen für Wohnungs-Score und Wohnungs-Status. Alle anderen (z. B. Keller, Garage,
  Estrich) werden gemessen, bewertet und alarmiert, aber in der Karte getrennt angezeigt.
- **Raumtypen**: Schlafzimmer, Aufenthaltsraum, Badezimmer, Küche, Arbeitszimmer, Kinderzimmer, Flur, Keller, Sonstiger Raum.
  Der Typ bestimmt die Grenzwerte: Ein Badezimmer verträgt nach dem Duschen viel Luftfeuchtigkeit, eine Küche beim Kochen mehr
  Feinstaub, NOx und VOC, ein Schlafzimmer soll kühler und frischer sein.

## Bewertung

Jeder zugeordnete Sensor wird einzeln bewertet: **gut**, **Warnung** oder **kritisch**, je nach Grenzwerten des Raumtyps.
Nicht jeder Raum braucht alle Sensoren; bewertet wird, was zugeordnet ist.

| Wert | Standardgrenzen (Aufenthaltsraum) |
|---|---|
| Temperatur | Warnung unter 19 °C / über 25 °C, kritisch unter 16 °C / über 28 °C |
| Luftfeuchtigkeit | Warnung unter 35 % / über 60 %, kritisch unter 25 % / über 70 % |
| CO₂ | Warnung über 1000 ppm, kritisch über 2000 ppm (Leitwerte des Umweltbundesamts) |
| Feinstaub PM2.5 / PM10 | Warnung über 15 / 45 µg/m³, kritisch über 35 / 100 µg/m³ (angelehnt an WHO-Leitwerte) |
| PM1 | Warnung über 10 µg/m³, kritisch über 25 µg/m³ |
| NOx-Index | Warnung über 50, kritisch über 150 |
| VOC-Index | Warnung über 150, kritisch über 250 |
| PM0.3 (Partikelanzahl) | Warnung über 150 pro cm³, kritisch über 600 pro cm³ |

Die Grenzen der anderen Raumtypen stehen in `profiles.py`. Die Werte für NOx, VOC und PM0.3 sind Faustwerte und keine Norm; die
Messwerte hängen stark vom Sensor ab. Passe sie bei Bedarf im Tab **Raumtypen** an, pro Raumtyp und
Wert (gilt für alle Räume dieses Typs). Die Prüfung verlangt die Reihenfolge «kritisch unter ≤ Warnung unter ≤ Warnung über
≤ kritisch über»; leere Felder werden nicht verwendet.

- **Score** (0 bis 100): 100 im guten Bereich, 75 bis 50 bei Warnung, 50 bis 0 bei kritisch. Der schlechteste Wert bestimmt
  den Raum-Score; der Wohnungs-Score ist der Mittelwert der Räume der Wohnung. Der Status ist der schlechteste Wert.
- **Einheiten** werden umgerechnet: °F und K, mg/m³ bei Feinstaub, Partikelzahlen pro 0,1 L, pro Liter und pro m³. Ein NOx-
  oder VOC-Sensor mit Konzentration (µg/m³, ppb) statt Index wird als unbrauchbar gemeldet.
- **Automatische Zuordnung**: über die Geräteklasse (Temperatur, Luftfeuchtigkeit, CO₂, PM1, PM2.5, PM10) und bei Sensoren
  ohne Klasse über Namen wie «NOx», «VOC», «PM0.3». Taupunkt, Aussenwerte und absolute Luftfeuchtigkeit werden übersprungen.

## Sensorstatus

Ein Sensor gilt als Problem, wenn er **nicht erreichbar** ist (`unavailable`, `unknown`, Entität fehlt), **still** ist (länger
als die eingestellte Zeit ohne Meldung, Standard 120 Minuten) oder **unbrauchbare Werte** liefert (keine Zahl, falsche
Einheit). Solche Sensoren fliessen nicht in den Gesundheitswert ein, sodass ein toter Sensor nie «alles gut» vortäuscht. Ein
Raum ohne einen einzigen brauchbaren Sensor hat den Status «Unbekannt». Pro Raum gibt es einen Binärsensor **Sensorproblem**.

## Dashboard-Karte

- Ring mit Wohnungs-Score, Zusammenfassung («1 kritisch, 2 Warnungen, 1 Sensorproblem»), Meldungen nach Schwere sortiert.
- Eine Kachel pro Raum mit allen Werten als Chips; Antippen des Raumnamens zeigt pro Wert den guten Bereich und den Zustand,
  Antippen eines Werts öffnet den Verlauf der Entität.
- Knöpfe **Stumm 1 h**, **Quittieren** und **Aufheben**; Hinweis bei ausgeschalteten Alarmen und während der Ruhezeit.
- Optionen: Titel, Räume ausserhalb der Wohnung anzeigen, nach Etage gruppieren, kompakt (kleine Raumkacheln) und eingeklappt (nur eine Zeile mit Score und Zusammenfassung; Antippen klappt Meldungen und Räume auf).
- Die Karte aktualisiert sich live über eine Websocket-Verbindung, nicht über Entitäten-Attribute.

## Alarme

Konfiguriert im Tab **Allgemein & Alarme** des Panels.

- **Stufen**: Warnung, Kritisch und Sensorproblem haben je eigene **Kanäle**, **Verzögerung** und **Wiederholung**.
  Standard: Warnung nach 10 Minuten per Benachrichtigung (Wiederholung alle 2 Stunden), kritisch nach 2 Minuten per
  Benachrichtigung und Ansage (alle 15 Minuten), Sensorproblem nach 30 Minuten (einmal).
  Die Verzögerung verhindert Meldungen bei kurzen Spitzen wie dem Duschen oder dem Öffnen des Backofens. Wird ein Wert
  schlechter, beginnt für die neue Stufe die Verzögerung neu.
- **Kanäle**: Benachrichtigung (`notify.*`, z. B. Companion-App; kritische Meldungen mit hoher Priorität und Kritisch-Ton),
  Lautsprecher, dauerhafte Benachrichtigung in Home Assistant, Skripte.
- **Lautsprecher**: Ansage über eine Text-to-Speech-Entität (`tts.speak`), optional mit einem Ton davor
  (Medien-URL oder `media-source://`). Es werden die Lautsprecher des Raums verwendet, sonst die Standard-Lautsprecher.
  Die Lautstärke wird, wenn eingestellt, vor der Ansage gesetzt und danach nicht zurückgesetzt.
- **Skripte** starten mit den Variablen `room`, `area_id`, `metric`, `level`, `value` und `kind`; damit lässt sich z. B. eine
  Lüftung einschalten.
- **Ruhezeiten**: Kritische Alarme kommen weiter als Benachrichtigung, Lautsprecher bleiben still und Warnungen warten bis
  zum Ende der Ruhezeit (beides einstellbar).
- **Entwarnung**: Ist ein Wert wieder normal (mindestens 2 Minuten lang, gegen Flattern), kommt eine Meldung und eine
  dauerhafte Benachrichtigung verschwindet. Nur wenn vorher eine gesendet wurde.
- **Stummschalten und Quittieren**: Dienste `roomflow_health.snooze` (Minuten, optional Raum), `roomflow_health.clear_snooze`
  und `roomflow_health.acknowledge` (beendet Erinnerungen, ein schlechterer Wert meldet sich wieder). Der Schalter **Alarme**
  schaltet alles stumm und merkt sich den Zustand.
- **Testen**: `roomflow_health.test_alert` sendet eine Testmeldung über die Kanäle einer Stufe.
- **Ereignis** `roomflow_health_alert` mit `type` (alert/recovery), `level`, `room`, `area_id`, `metric`, `value`, `unit`,
  `message`, `test`: für eigene Automationen.

## Entitäten

Pro Raum (Gerät «Raumname»): **Gesundheits-Score**, **Luftqualität** (Status ok, warning, critical, unknown, mit den
Attributen `issues`, `sensor_problems`, `values`) und **Sensorproblem**. Dasselbe für die Wohnung (Gerät «Wohnung», der Name
ist einstellbar), dazu der Schalter **Alarme**.

## Bekannte Grenzen

- Der Teil, der mit Home Assistant spricht (Config Flow, Panel, Websocket, Entitäten, Karte im Browser), wurde ohne laufende
  Home-Assistant-Instanz geschrieben und nur gegen Attrappen getestet. Fehler dort sind möglich; Logs unter
  `custom_components.roomflow_health` helfen bei der Suche.
- Alarmzustände (Stummschaltung, laufende Meldungen) werden nicht über einen Neustart gerettet; nach dem Start beginnt die
  Verzögerung neu.
- Grenzwerte gelten pro Raumtyp, nicht pro einzelnem Raum. Für einen Sonderfall den Typ «Sonstiger Raum» verwenden und dessen
  Grenzen anpassen.
- Die Bewertung ist ein Hinweis auf das Raumklima und keine medizinische Aussage. Bei Rauch, Gasgeruch oder Verdacht auf
  Kohlenmonoxid gehören Rauch- und CO-Melder und der Notruf dazu, nicht diese Integration.

## Ideen für später

Verlauf und Trends über die Statistik, Vergleich mit Aussenwerten (Lüften lohnt sich nur, wenn draussen besser), Schimmelrisiko
aus Temperatur und Luftfeuchtigkeit, tageszeitabhängige Grenzen (Schlafzimmer nachts strenger), Anzahl Personen im Raum,
automatisches Lüften oder Luftreiniger-Steuerung als eingebaute Aktion, Wochenbericht.

## Tests

```
pip install pytest
pytest
node --test tests/js/card.test.mjs tests/js/panel.test.mjs
```

Die Python-Tests decken Einheiten, Bewertung, Score, Sensorerkennung, Alarmlogik (Verzögerung, Wiederholung, Ruhezeiten,
Stummschaltung, Entwarnung) und die Alarmzustellung des Managers gegen ein Home-Assistant-Double ab; die JavaScript-Tests prüfen die Panel-Logik
(Grenzwerte, eigene Typen, Zuordnung) und rendern Karte und Panel mit einem minimalen DOM-Double. Beides braucht kein Home Assistant.
