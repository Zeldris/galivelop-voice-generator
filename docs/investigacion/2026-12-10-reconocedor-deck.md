# Reconocedor de fonemas en la Deck (paso P6 de 0.5.0, 2026-12-10)

## Qué hay

- Modelo [facebook/wav2vec2-xlsr-53-espeak-cv-ft](https://huggingface.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft)
  (Apache-2.0), revisión `2c733782da5604684829819a5eb744c193fe9398`, 1,26 GB en `<datos>/engine/verif/phonemes/`. Lo
  baja `bash instalar.sh --verif`, con sha256 por archivo.
- `verif/phonemes.py` (venv del filtro: torch 2.15.0+cpu, transformers 5.23.0) y `gvoice/recognizer.py`. Se ejecuta
  desde el repo, como el filtro: el instalador no copia nada a la carpeta de datos. Sin phonemizer ni espeak.
- Audios largos: ventanas de 20 s con 2 s de contexto a cada lado.

## Medido

Steam Deck, 4 hilos de torch, CPU, `nice -n 19 ionice -c3`, diez tomas aprobadas de `proyectos/portal/final/`. La
máquina **no estaba en reposo** (carga media de 5,7 a 7,1): en reposo debería ir igual o mejor.

- Carga (importar torch y transformers y leer el modelo): 9,9 s la primera vez; 453 MB de memoria residente al acabar.
- Con el modelo ya en la caché de disco, una toma de 6,7 s por `recognizer.recognize` (proceso, carga e inferencia):
  7,0 s en total.
- 257,3 s de audio en 102,2 s: **0,40 s de cómputo (reloj) por segundo de audio** (de 0,34 a 0,51; el tiempo de CPU es
  unas tres veces el de reloj). A ese ritmo, las 376 tomas de `final/` (9.325 s) son algo más de una hora.
- Pico de memoria residente: **2,2 GB** (1,66–1,78 GB con tomas de 6 s; no sube con la longitud a partir de 30 s).

| Toma | Audio (s) | Cómputo (s) | Pico RSS (MB) | Fonemas |
|---|---|---|---|---|
| gl/toveriai/04-galeria | 6,48 | 3,06 | 1657 | 80 |
| es/toveriai/04-galeria | 6,72 | 2,53 | 1783 | 86 |
| en/galivelop-image-generator/04-galeria | 6,64 | 3,41 | 1783 | 78 |
| es/galivelop-runtime/01-cabecera | 15,28 | 7,24 | 1987 | 186 |
| en/alvaro-garcia-grana/02-sobre | 20,71 | 8,88 | 2133 | 240 |
| gl/galivelop-models/06-avance | 20,89 | 7,00 | 2133 | 251 |
| es/tarkor/07-avance | 29,20 | 10,27 | 2135 | 345 |
| en/galivelop-developer/04-fiarse | 31,01 | 10,79 | 2154 | 314 |
| gl/galivelop-runtime/02-vistazo | 31,64 | 11,70 | 2159 | 342 |
| gl/inicio/02-proyectos | 88,77 | 37,33 | 2190 | 1050 |

Ventanas frente al archivo de una vez (dos tomas de unos 30 s): 2 diferencias en 345 fonemas y 6 en 342, casi todas
entre sonidos vecinos (/ɾ/ y /r/, /d/ y /ð/, /ŋ/ y /n/).

## Qué oyó (una frase por lengua, como salen de `recognize`)

- **gl** «Na galería tes capturas da web funcionando, para que vexas como se ve unha análise antes de probala.»
  `n a ɣ a l e ɾ i a t e s k a p t u ɾ a s ð a w e b f u n θ j o n a n d o p a ɾ a k e β e ɕ a s k o m o s e β e u n ɡ a a n a l i θ e a n t e s ð e p ɾ o β a l a`
- **es** «En la galería tienes capturas de la web funcionando, para que veas cómo se ve un análisis antes de probarlo.»
  `e n l a ɣ a l e ɾ i a t j e n e s k a p t u ɾ a s ð e l a w e b f u n θ j o n a n d o p a ɾ a k e β e a s k o m o s e β e u n a n a l i s i s a n t e s ð e p ɾ o β a r l o`
- **en** «In the gallery you will find images from the pilot, to see how the projects evolve from one round to the next.»
  `ɪ n n ð ə ɡ æ l ə ɹ i j u w ɪ l f aɪ n d ɪ m ɪ dʒ ɪ z f ɹ ʌ m ð ə p aɪ l ə t t ə s i h aʊ ð ə p ɹ ɑ dʒ ɛ k t s ɪ v ɔ l v f ɹ ʌ m w a n ɹ aʊ n d t ə ð ə n ɛ k s t`

## Para la comparación (P7)

- `recognize` solo quita las marcas de acento y de duración. Lo demás llega como lo escribe el modelo.
- El /ʃ/ gallego sale a menudo como **ɕ** (`vexas` → `β e ɕ a s`; 11 ɕ y 5 ʃ en las cuatro tomas gallegas).
- Los alófonos de b d g salen como **β ð ɣ**: hay que plegarlos en /b d ɡ/, como ya hace `gvoice/cotovia.py` con
  Cotovía.
- `unha` salió como `u n ɡ a` (/ŋ/ partido en dos).
- Aparecen fonemas de fuera del castellano y del gallego en tomas gallegas (`eɪ`, `aɪ`, `oɪ`, `œ`, `v`, `ɹ`, `dʒ`).
- `inicio_s` y `fin_s` son las tramas (20 ms) en las que el modelo marca el símbolo, casi siempre una sola: sirven
  para decir el segundo, no la duración del sonido.
