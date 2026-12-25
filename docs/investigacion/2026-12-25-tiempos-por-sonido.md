# Tiempos por palabra y por sonido (P-59774g, 2026-12-25)

Pregunta de `galivelop-anime-generator`: ¿se puede dar, junto a cada audio, cuándo empieza y acaba cada palabra y cada
sonido, con unos 40 ms de precisión? **Sí, en castellano y en inglés**, sin motor ni modelo nuevos.

## Método

El texto ya se sabe, así que no se transcribe: se alinea.

1. `gvoice.espeak` da los fonemas esperados, por palabra y en los símbolos del reconocedor.
2. El reconocedor del filtro (`verif/phonemes.py`, wav2vec2) da la probabilidad de cada símbolo cada 20 ms. Un Viterbi
   de CTC con los fonemas esperados dice en qué trama suena cada uno. Eso solo da un punto por sonido, no su duración.
3. El corte entre dos sonidos se busca en la señal entre sus dos puntos: programación dinámica sobre 26 bandas mel cada
   5 ms, que deja cada tramo lo más uniforme posible, con un tirón suave (`prior` 80) hacia el centro.
4. Una oclusiva o africada (p t k b d ɡ tʃ dʒ) son dos tramos, cierre y suelta. Sin eso, el cierre se iba al sonido
   anterior o a una pausa, y es justo cuando los labios están cerrados.
5. Pausa: 90 ms o más a 28 dB por debajo del nivel del habla, entre dos palabras; 150 ms si la siguiente empieza por
   oclusiva. El nivel es el percentil 95 de las tramas a menos de 60 dB de la más alta. Con 28 dB la precisión en TIMIT
   es la misma que con 33 y no se come la pausa con respiración tras «pilot» en el ejemplo inglés.
6. Cada sonido dura al menos una trama acústica (5 ms), dos si es oclusiva.

## Medido

Error del **inicio**, contra tres verdades distintas, medido con el código de `verif/timings.py` (`final.py`). El
**final** de palabra (TIMIT): mediana 8 ms, 86 % a 40 ms o menos y 97 % a 80 ms o menos. El reconocedor
cuesta unos 0,4-0,5 s por segundo de audio en la Deck; alinear, menos de 0,5 s por audio de 50 s.

| Verdad | Qué | n | Mediana | p90 | ≤ 20 ms | ≤ 40 ms | ≤ 80 ms |
|---|---|---|---|---|---|---|---|
| TIMIT, a mano, mitad reservada | sonidos, en | 2421 | 7 ms | 36 ms | 78 % | **91 %** | 99 % |
| TIMIT, a mano, mitad reservada | palabras, en | 701 | 8 ms | 47 ms | 75 % | **88 %** | 97 % |
| Sintetizador espeak-ng, no oclusivas | sonidos, es | 261 | 6 ms | 27 ms | 81 % | **97 %** | 100 % |
| Sintetizador espeak-ng, no oclusivas | sonidos, en | 224 | 6 ms | 26 ms | 87 % | **95 %** | 98 % |
| Lectora, /s/ localizada por su energía aguda | inicio, es | 119 | 5 ms | 11 ms | 99 % | **100 %** | 100 % |
| Lectora, /s/ localizada por su energía aguda | inicio, en | 77 | 8 ms | 22 ms | 90 % | **95 %** | 100 % |

- Los ajustes se eligieron con la otra mitad de TIMIT (otros locutores); espeak y la lectora no se usaron para
  ajustar, salvo el umbral de pausa (33 → 28 dB), que se cambió al ver pausas con respiración en tomas de la lectora.
- Con solo los puntos del reconocedor, sin el paso 3, la mediana sube de 7 a 13 ms; a 40 ms el porcentaje es el mismo.
- **Peor donde no hay un borde claro**: vocal con vocal, y /l/, /ɹ/, /w/ junto a vocal (69-75 % a menos de 40 ms en la
  primera pasada, sin el cierre aparte).

## Límites

- **En castellano no hay marcas humanas**: la mejor base libre que se encontró (DIMEx100) es solo para uso académico y
  no se bajó. La cifra es de habla sintética de espeak y de las eses de la lectora.
- espeak marca una oclusiva en la suelta y aquí empieza en el cierre, unos 36 ms antes: esas no se comparan.
- De las 154 eses de la lectora en castellano, el detector de energía localizó 119; las otras 35 no están medidas.
- MP3 frente a WAV: una sola toma probada (6,7 s), 5 ms de diferencia como mucho. Los tiempos valen para el archivo cuya
  huella llevan. Gallego, sin medir.

## Texto que no es el del audio

Parte de los fonemas esperados que el reconocedor oye (log-probabilidad de −6 o más), en doce audios de la entrega del
2026-12-23: con su texto, 0,99-1,00; con el de otro audio, 0,39-0,74. Con dos palabras cambiadas, 0,94-0,99: **no se
distingue** por esa cifra.

Si falta un trozo del texto tampoco baja, y la alineación da tiempos falsos sin avisar. Se detecta por los **sonidos sin
texto**: rachas del símbolo más probable de cada trama (sin el blanco) que empiezan en un hueco entre dos picos, o antes
o después de todos, sin contar la que contiene el pico siguiente. Con 2 o más en un hueco, error. Con el texto bueno (12
audios de la lectora y 160 de TIMIT) nunca pasa de 1; una racha igual que la anterior no cuenta, porque el reconocedor a
veces repite un sonido (la «t» de «advisement»). Con una palabra quitada del medio salta en el 88-92 % de los casos; con
tres, en el 100 %; quitadas del principio o del final, del 83 % al 100 % (`falta.py`).

## Datos

TIMIT, muestra de NLTK (160 frases, 16 locutores; CC BY-NC-SA, solo para medir, no se redistribuye). Todo, con los
scripts, en `/run/media/deck/SD128/galivelop/galivelop-voice-generator/tiempos/` (`align.py`, `evalua.py`, `otras.py`,
`ajeno.py`, `falta.py`, `final.py`). Ojo: una copia del audio por trama en un borrador llenó la memoria de la Deck y
`earlyoom` lo cortó; los scripts se corren con `ulimit -v 4000000`.
