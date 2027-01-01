# Medir sonidos sin palabras (gritos, risas, onomatopeyas)

Pedido de la persona el 2026-12-30, tras rechazar unos gritos que sonaban a canto y risa. El filtro de habla (WER,
cortes, nota) no dice nada de estos sonidos.

## Método

AST entrenado con AudioSet (`MIT/ast-finetuned-audioset-10-10-0.4593`, BSD-3, 527 clases: grito, llanto, risa, canto,
suspiro, gruñido, habla…). Pesos en `<datos>/models/ast-audioset`; corre en CPU con el venv `engine/verif`. Prototipo:
`<datos>/proyectos/tarkor/grito-nino-2026-12-30/sonido.py -g`.

| Audios | Lo que dice el clasificador |
|---|---|
| Habla (Gorhorn, 4) | habla 0,79 |
| Gritos de diseño de voz, rechazados de oído (16) | llanto 0,16, gemido 0,13, grito 0,11 (máximo 0,29) |
| Gritos clonados de los orcos aprobados, subidos de tono (36) | habla 0,45, suspiro 0,14; grito ≤ 0,09 |

## Gritos reales CC0 (Freesound)

51 descargados: los mejores marcan grito 0,67; pasados a orco niño (tono con `rubberband`, saturación y trémolo de 70 Hz), hasta 0,85. El clasificador reconoce así los gritos verdaderos: umbral provisional, grito ≥ 0,5, pendiente del oído. Scripts `busca_cc0.py` y `sonido.py` junto al proyecto.

## Cómo se hacen en el cine (2026-12-30)

La persona oyó la toma de MOSS (grito 0,62): «mejor, pero muy agudo y demasiado ruidoso». Medida: tono ~1300 Hz, HNR
3,9 dB, −6 LUFS, todo comprimido. El clasificador no ve ni la agudeza ni el ruido: hay que medirlos aparte.

- **El ruido viene de comprimir y saturar.** Dan agresividad, pero ensucian: pasarse y luego retirar
  ([Farmer, A Sound Effect](https://www.asoundeffect.com/creature-sound-design)).
- **Bajar poco el tono:** bajarlo mucho quita energía. Orcos de Moria, crías de elefante marino; dolor de los uruks,
  leones marinos. Humano y animal van **seguidos, no superpuestos**
  ([Farmer, Designing Sound](https://designingsound.org/2010/09/30/david-farmer-special-the-lord-of-the-rings-exclusive-interview/)).
- **Ronquera regular en vez de ruido:** los subarmónicos bajan el tono percibido 2,8 semitonos y la modulación de
  amplitud 2,2; el caos lo baja más (4,2), pero es lo más áspero
  ([Anikin y otros, 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8261225/)).

Lo probado con eso (`c/orco.py`, `c/mezcla.py`; medidas con `perfil.py`): grito humano CC0, −2 a −4 semitonos,
subarmónico atado al tono, sin saturar. Tono ~340 Hz, HNR ~8 dB, grito 0,55. El león marino debajo a −9 dB hunde el
grito a 0,1-0,2 y suena a rugido; a −20 dB no estorba.

**Transcribir siempre la base:** la mejor (Freesound 149825) grita «No! No!» y el clasificador no avisa. Sin sus
primeros 0,36 s (la «n») y subida 1-2 semitonos sale «Aaah», grito 0,63-0,68, HNR ~8 dB, tono 230-300 Hz (mediana).

## 2026-12-31: niño orco, segundo intento

La persona rechazó los dos gritos anteriores: «parece más ruido que un grito». Quiere un niño orco de unos 10 años,
ronco, «casi un rugido + grito, como el de una bestia». Trabajo en `tarkor/grito-nino-2026-12-30/d/` (`<datos>`).

- **El umbral de grito ≥ 0,5 no predice su oído.** Los rechazados daban 0,56 y 0,64. De 40 gritos reales de Freesound
  (elegidos por título, sin oírlos), solo 5 llegan a 0,5. Queda como orientación, no como filtro.
- **Lo que sí se ve en el espectrograma:** los rechazados son una línea plana de 2,8 s; los reales arrancan, suben, se
  rompen y caen. La variación de nivel y de brillo (`contorno.py`) no los separa: aún no hay medida automática.
- **Ronquera real, no sintética.** Solo remuestreo (tono y tamaño a la vez), sin subarmónico, saturar ni estirar (`cria.py`).
- **Niño y rugido humano a la vez, como una sola boca:** el grito de un niño de 10 años (219685, CC0) bajado 5-7
  semitonos y un rugido de estudio (265554, CC0) subido 3-4, que sigue la fuerza del niño (`ronda5.py`). Grito 0,42-0,52
  y HNR 6,6; el niño solo da 0,03-0,13 y HNR 20 (limpio). En secuencia (rugido y luego niño) se queda en 0,12-0,28.
- **Animales delante** (tigresa, oso, león): hunden el grito y quedan como dos sonidos pegados.
- **Leer la ficha de cada base, no solo la licencia:** 866007, la que mejor medía, está hecha con IA según su autor aunque
  ponga CC0; se descartó (`ficha.py`).

**Lo que oyó (2026-12-31).** Niño y rugido superpuestos (A y B): rechazados, «como 3 sonidos a la vez, totalmente
inverosímiles», aunque eran los que mejor puntuaban. El de una sola garganta en secuencia (C, grito 0,11): «el único
grito de verdad», pero «es todo garganta, como hacer gárgaras»; le falta «algo de melodía».

- **Nunca dos voces a la vez.** Una garganta, o tramos seguidos con el tono casado en la unión.
- **La melodía se mide** (`melodia.py`: nota y HNR cada 0,1 s). La C tenía 0,9 s clavados en 774 Hz, HNR −1 a 3.
- **Se arregla sin añadir nada** (`ronda6.py`): promedio con los periodos vecinos, que refuerza la nota y baja la gárgara
  (HNR 2,6 → 6,4 a media fuerza), y remuestreo variable para que suba y caiga. Falta su oído.

## 2026-12-31: rechazados C1, C2 y D; se cambia la validación

«Horribles». Reforzar la nota no era lo que pedía: aquí solo va el grito de garganta y la música es de music-generator.
Referentes de la persona: **Grom Hellscream, un Uruk-hai y Groot**.

- **Fallo de la validación:** clasificador, HNR y nota se miraban sin compararlos con un grito de criatura bueno. Los
  valores «mejoraban» y el oído rechazaba. Ninguna de esas medidas aprueba ya un grito por sí sola.
- **Qué son los referentes:** Groot es la voz de un actor, Vin Diesel, con cambio de tono
  ([Time](https://time.com/4754853/baby-groot-voice-vin-diesel-guardians-galaxy-2)); los uruks llevan leones marinos en
  los gritos de dolor (Farmer, arriba). De cómo se grabó el de Grom no se encontró nada fiable.
- **Hipótesis, sin probar:** nuestros gritos son demasiado agudos y pequeños (nota mediana 480-615 Hz en los
  presentados) porque el remuestreo sube a la vez el tono y el tamaño de la boca.
- **Orden de trabajo:** 1) los tres referentes en `~/Desktop/para-escuchar/referencias-grito/`, solo para medir; 2) la medida
  tiene que poner lejos de ellos los 7 rechazados; 3) buscar una sola interpretación humana cercana; 4) solo entonces, presentar.

### Varias vías (pedido de la persona: probarlas todas)

Farmer ([entrevista](https://designingsound.org/2010/09/30/david-farmer-special-the-lord-of-the-rings-exclusive-interview/),
[preguntas](https://designingsound.org/2010/10/01/david-farmer-special-reader-questions/)): uruks de leones marinos, tigres y
leopardos; orcos de Moria, de crías de elefante marino. Humano y animal van seguidos, y el tono se mueve poco. Smaug, en
cambio, va pasado por vocoder con caimanes ([A Sound Effect](https://www.asoundeffect.com/creature-sound-design)). De cómo se
hicieron los gritos de Groot y Grom no se encontró nada fiable.

- **Material CC0:** limpios, tigre 263115, burro 675411, chimpancé 675431. Los leones marinos tienen fondo (4-18 dB) y de elefante
  marino no hay. 611721 («Big Lion Roar») es una persona imitando.
- **Vías** (`d/ronda7.py`, `n7/`): animal solo, persona sola, fusión y seguidos. **Fusión** (`d/funde.py`): la vibración es del
  animal y la forma de la boca, de la persona; no se suman dos sonidos.
- **Pegar gargantas deja un salto visible** en el espectrograma (C2, D y la vía «seguidos»). `ronda8.py` lo evita: una sola
  boca humana continua, y debajo la vibración pasa del animal a la persona con el tono casado.
- **La costura como medida (`costura.py`) no filtra:** gritos reales 2,3-6,6 dB, rechazados 2,5-11,5. Descartada.

### Comparar con referentes (2026-12-31): la primera medida que coincide con el oído

La persona pidió bajar clips de Grom, uruks y Groot: están en `ref/` (audio de YouTube, **solo para medir**: no se mezcla, no se
entrega, no se sube). Sirven 54 golpes de uruk. Los de Groot llevan música y voces encima, y en el principal de Grom AST oye
habla 0,77 y música 0,74: ninguno de los dos vale para medir.

- **Qué fallaba:** energía en 80-300 Hz: uruks −6 dB, los seis rechazados −36 a −50. Regularidad de la vibración:
  0,56 frente a 0,71-0,89. Al subir el tono para que sonara a niño se perdía el pecho, y la garganta quedaba limpia.
- **`d/timbre.py` + `d/parecido.py`:** distancia a los uruks con 7 rasgos (sin tono: con tanto grave el medidor falla). Cada
  referente medido contra los de otros vídeos: mediana 0,97, p90 1,86 (umbral). Los seis rechazados dan 1,99-2,84, todos fuera,
  y el más cercano es C, el único que gustó algo.
- **Límites:** solo seis rechazados, y los rasgos se eligieron viéndolos. La ronda 9 lleva EQ hacia esos mismos valores, así que
  su «dentro» es en parte circular: descarta, no aprueba. Tampoco ve gárgaras ni balidos (la fusión tigre + persona da «dentro»
  y AST oye una oveja): siguen haciendo falta AST, espectrograma y el oído.
- **Ronda 9 (`d/ronda9.py`):** `rompe()` hace saltar la vibración de la propia voz 1 de cada 2-3 golpes, con temblor (una sola
  garganta), y `pecho()` devuelve el cuerpo con EQ por bandas. AST con uruks de control («Roar» 0,73-0,79): oso +3 y tigre roto,
  0,80; el grito humano roto suena a lancha motora (rotura demasiado regular): fuera.
- **Ronda 10 (`d/ronda10.py`):** oso y tigre en cría. «Roar»: oso +5 0,65, +7 0,44; tigre +3 0,64, +6 0,59. Con boca humana baja a
  0,24-0,26: descartada.
- **Ronda 11 (`d/ronda11.py`), método de la persona:** del adulto bueno, menos volumen, menos rasgado y menos grave. Oso +3 0,62,
  +5 0,39; tigre 0,20 y 0,14: el tigre necesita el rasgado, porque sin él la vibración queda limpia.
- **Presentados:** adulto y niño de cada uno, `~/Desktop/para-escuchar/grito-orco-{oso,tigre}-*.wav`. Whisper solo da sus frases
  inventadas de cuando no hay habla («Gracias por ver el video»).
- **Oído de la persona (2026-12-31):** «lo tienes! osea la base está», pero suenan a su animal. Hay que humanizarlos sin
  ensuciarlos y, después, probar fauna más exótica.

## De animal a orco: crear, no copiar

La persona precisó que uruks, WoW y Warhammer son la idea, no el modelo: importa entender cómo se llega a ese resultado. Sus
clips (`ref/`, `ref/orcos/`) solo sirven para mirar y medir.

**Lo que cuentan los que los hacen:**

- [Blizzard, rugido del Zandalari Battlesaur](https://wowcenter.pl/Blue-Tracker/257816/Under-the-Hood-Anatomy-of-Sound-Design):
  la base es un actor (dos tomas editadas); el oso da tamaño y el tigre los rugidos; todo se une en una sola voz.
- [David Farmer](https://www.asoundeffect.com/creature-sound-design): tigres y leones dan tamaño y aspereza, no el bramido
  tonal; respiraciones y piezas expresivas pequeñas «stitch a creature together»; mejor un sonido que funcione sin forzarlo.
- [David Philipp, criaturas de Total War: Warhammer](https://designingsound.org/2018/01/08/sound-designer-closeup-an-interview-with-the-noiseworks-co-founder-david-philipp/):
  tono, volumen y EQ por capa; si no funciona, se descarta.

**Lo que se ve en los clips:** el grito de orco abre la boca de golpe (0,15-0,2 s, «uA») y aguanta bajando despacio. El animal
sube y baja como una colina o va a tirones. Es una observación sobre pocos clips, de espectrograma: falta el oído.

- **Ronda 12:** boca humanoide calculada (formantes) en lugar de la del animal: limpia, pero el cambio es sutil.
- **Ronda 13:** además, un solo aliento. En el oso baja el margen sobre el fondo (18 dB, eran 25-26).
- **Ronda 14:** tono, rasgado, apertura y fuerza movidos por un mismo gesto; sigue siendo una colina.
- **Ronda 15 (`d/ronda15.py`):** apertura de golpe y sostén («abre»), o rotura al quedarse sin aire («quiebra»). Una sola
  garganta, nada sumado. Margen sobre el fondo 26-30 dB; siseo de −25 a −31 dB.
- **Gramática del grito (`d/boca.py`, `d/gramatica.py`; idea de la persona: medir vocales y duración, no inventarlas).** 132
  gritos de 17 clips (uruks, orcos de WoW, Warhammer y bibliotecas de efectos), medianas: dura 1,35 s (cuartiles 1-1,9); abre en
  0,18 s; −4 dB a la mitad y −8 al 80 %. Vocal «aaaeh»: una «a» oscura que tira a «e» (F1 ≈ 700, F2 ≈ 1400-1600); «u» y «o»
  son raras, así que el «uA» de la ronda 15 era un invento. La vocal es aproximada: la garganta rota emborrona las resonancias, y
  los seis golpes de `wow-D9oWZ` parecen variaciones de uno.
- **Ronda 16 (`d/ronda16.py`):** ese gesto con nuestras cuatro gargantas, en corto (1,24 s) y largo (1,8 s). Abre en 0,15-0,27 s,
  −1,4 a −4,4 dB a la mitad y −8 a −9,5 al 80 %; margen sobre el fondo 29-32 dB (la base, 25-26). En el tigre la vocal sale menos
  clara que en el oso.
- **Animal o humanoide (`d/quien.py`, suma de clases de AST; `d/n13-quien.tsv`), ronda 16:** humano/animal: niño tigre corto
  0,75/0,08 (el mejor de todas las rondas), adulto tigre corto 0,29/0,06, niño oso corto 0,12/0,05; adulto oso corto 0,04/0,20 y
  largo 0,08/0,07: no se presentan. Control, gritos de orco: 0,60-1,12 frente a 0,01-0,08. Los cortos ganan a los largos salvo en
  el oso adulto. **Presentados** los tres primeros (`grito-orco-nuevo-*`), a la espera de oído.
- **Oído de la persona (2026-12-31):** «lo tenemos» con el adulto de tigre (`grito-orco-nuevo-3`), que queda elegido como adulto. El
  niño que AST daba como mejor no fue el elegido: AST descarta, no elige.
- **Ronda 17 (`d/ronda17.py`):** el niño, derivado del adulto elegido como pidió la persona: +2, +3,5 y +5 semitonos, rasgado 65 % o
  35 %, −4 dB bajo 300 Hz y −4 dB de volumen. Mismo gesto y margen sobre el fondo de 33 dB.
  Humano/animal en AST: con rasgado 65 %, 0,67/0,10, 0,65/0,14 y 0,50/0,18 (de grave a agudo); con 35 %, animal 0,26-0,28 y
  «Meow» en el más agudo: fuera. **Presentados** los tres de 65 % (`grito-orco-nino-*`).
- **Oído de la persona sobre la 17:** «suena un poco aspiradora al final por aguantar esa vocal». Medido (`d/vida.py`, por tercios): nota
  clavada medio segundo (247-250 Hz), temblor a mitad 0,9-1,1 dB (reales 1,3-2,0), timbre casi quieto y soplido subiendo 4-6 dB. No es
  zumbido de la grabación: es estirar, igualar la fuerza y quitar rugido. **El filtro medía el grito entero; ahora, por tercios**: el
  temblor no baja de 1,3 dB en ninguno (el adulto elegido pasa justo; los tres niños de la 17, no).
- **Ronda 18 (`d/ronda18.py`):** mismo tigre sin su cola de aliento, 1 s, fuerza menos igualada, nota, boca y fuerza con temblor irregular,
  rugido a ráfagas y final que se cierra. Tres gestos: `vivo`, `quiebra`, `empuje`. Temblor 1,4-2,1 a mitad y timbre 2,8-3,8.
  Humano/animal en AST: `vivo` 0,65/0,09, `empuje` 0,30/0,04; `quiebra` 0,11/0,04 con «Vehicle» y «revving» delante: fuera (la caída de
  nota suena a acelerón). **Presentados** `vivo` y `empuje` con temblor moderado (`grito-orco-nino-4` y `-5`).
- **Cierre (2027-01-01):** la persona no nota mejora en la 18: «cada vez que te pido editar una voz pierde eso que lo hace ser natural».
  Se usa el adulto. `vida.py` y AST decían que la 18 estaba bien y su oído no: esas medidas descartan, pero no prueban naturalidad.
  Lo que quede por probar para un grito joven tiene que **generarlo** de una vez, no editar uno aprobado.
- **Fauna exótica CC0 en Freesound:** nada de koala, aullador, demonio de Tasmania, ciervo, morsa ni caimán; sobre todo gorilas,
  y varios son personas imitándolos. Quedan otras fuentes.

## Lo que falta

- **Oído:** confirmar el umbral con la persona, por cada tipo de sonido.
- **B:** probar un modelo que genere efectos de sonido y compararlo con los gritos reales.
- Los gritos de orco aprobados (palabras cortas) salen como habla y gruñido: no sirven de referencia positiva.
- Medidas a mano (aspereza de 30-150 Hz, Arnal y otros 2015; temblor del tono): la aspereza se confunde con una voz
  grave; quedan como apoyo, no como filtro.
- Cuando valga, pasa a `gvoice` como filtro de sonidos, con tests.
