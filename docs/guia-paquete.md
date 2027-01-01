# Guía del paquete de voces

Cómo usa un juego o una web la carpeta que escribe `gvoice pack export`. No hace falta conocer el generador.

Resumen: las frases de `lines/` van **en seco** (sin efectos); una frase nueva se genera con el motor `qwentts.cpp` y
la huella de la voz; a las dos se les aplica después, con `ffmpeg`, la cadena de efectos de la voz.

## 1. Qué hay en la carpeta

```text
pack.json                     índice del paquete
voices/<voz>/voice.json       la voz: idioma, huellas, efectos, origen
voices/<voz>/reference.wav    audio de referencia
voices/<voz>/reference.txt    lo que dice ese audio, palabra por palabra
voices/<voz>/prints/<modelo>.spk y .rvq    huellas de la voz para ese modelo
effects/<nombre>.json         cadena de efectos (y sus respuestas de impulso, si las usa)
lines/<frase>.wav             frases ya generadas, en seco
```

Las claves de voz y de frase pueden llevar `/`: entonces son subcarpetas (`lines/vera/hola.wav`).

`pack.json`:

| Clave | Qué es |
|---|---|
| `formatVersion` | Versión del formato; esta guía describe la 1 |
| `engine.commit` | Commit de `qwentts.cpp` con el que se hizo |
| `models` | Modelos Base para los que se pidieron huellas, con su `sha256`. Una voz puede traer menos: manda `prints` de su `voice.json` |
| `codec` | El códec que pide el motor para generar, con su `sha256`. Un paquete anterior puede no traerlo |
| `device` | Dispositivo, si todo salió del mismo |
| `voices` | Claves de las voces |
| `lines` | Por clave: `audio`, `voice`, `text` y `locale` |
| `files` | Todos los archivos del paquete, menos `pack.json` |

En `voice.json`, las rutas de `reference` y `prints` son relativas a la carpeta de la voz. `effects`, si está, es el
nombre de la cadena (`effects/<nombre>.json`); sin él, la voz se oye tal cual.

Para validar la carpeta, con `gvoice` instalado (repositorio `galivelop-voice-generator`):

```sh
gvoice pack check <carpeta>     # sale con 0 si es válida; con --json, la lista de problemas
```

Comprueba los esquemas, que no falte nada de lo nombrado, que ninguna ruta salga de la carpeta y que los WAV se lean.
No comprueba los modelos.

## 2. Reproducir una frase pregenerada

1. Busca la frase en `pack.json` → `lines`: su `audio` y su `voice`.
2. Lee `effects` en `voices/<voz>/voice.json`. Si no hay, reproduce el WAV.
3. Si hay, aplica con `ffmpeg` los pasos de `effects/<nombre>.json`, en orden, unidos por comas: en un solo `-af` si la
   cadena no tiene `reverb`; si lo tiene, en un `-filter_complex` (abajo).

| `type` | Filtro de `ffmpeg` |
|---|---|
| `highpass` | `highpass=f=<freqHz>` |
| `lowpass` | `lowpass=f=<freqHz>` |
| `equalizer` | `equalizer=f=<freqHz>:width_type=o:w=<widthOctaves>:g=<gainDb>` |
| `gain` | `volume=<gainDb>dB` |
| `denoise` | `afftdn=nr=<30 × strength, mínimo 0.01>:nf=-45:tn=1:tr=1` |
| `dereverb` | `agate=threshold=0.01:ratio=<1.5 + 4.5 × strength>:attack=5:release=<300 − 240 × strength>:knee=4` |
| `trimSilence` | `S,areverse,S,areverse`, con `S` = `silenceremove=start_periods=1:start_threshold=<thresholdDb>dB:start_silence=<marginMs / 1000>:detection=peak` (`marginMs`: 100 si falta) |
| `loudnorm` | `loudnorm=I=<targetLufs>:TP=<truePeakDb, -1.5>:LRA=<lra, 11>`, en dos pasadas (abajo) |
| `saturation` | `volume=<G>dB,asoftclip=type=tanh,volume=<−G>dB`, con `G = 20 · log10(5 × drive)`. Con `drive` < 0.001, `anull` |
| `chorus` | `aresample=<R>,asplit[dI][wI];[wI]apad=pad_len=<V>,vibrato=f=<rateHz>:d=<depth>,atrim=start_sample=<V>,asetpts=PTS-STARTPTS,adelay=delays=<delayMs>:all=1,volume=<wet, 0.5>[rI];[dI][rI]amix=inputs=2:normalize=0` |
| `pitch` | `aresample=<R>,asplit[pI][qI];[pI]volume=0[zI];[qI]apad=pad_dur=0.5,asetrate=<S>,<T>,aresample=<R>[sI];[zI][sI]amix=inputs=2:duration=first:normalize=0`. Con 0 semitonos, `anull` |
| `reverb` | `aresample=<R>,apad=pad_len=<P>,asplit[dI][wI];[K:a]aresample=<R>:ochl=mono:rematrix_maxval=1,volume=<r / R>[iI];[wI][iI]afir=irnorm=-1:irfmt=mono,volume=<wet, 0.3>[rI];[dI]volume=<dry, 1>[xI];[xI][rI]amix=inputs=2:normalize=0` |

Al final va siempre `aresample=<R>`.

En la tabla:

- `R` es la frecuencia del WAV de entrada (las voces del motor son de 24000 Hz).
- `V = redondear hacia arriba(R / 200)`: las muestras (5 ms) que retrasa `vibrato` y que se le quitan.
- `I` es la posición del paso en la cadena, desde 0: solo sirve para que las etiquetas no se repitan.
- `S = redondear(R × 2^(semitones / 12))`. `T` es `atempo=<R / S>`; si `R / S` pasa de 2 o baja de 0.5, se parte en
  varios: `atempo=2` (o `atempo=0.5`) hasta que lo que quede esté entre 0.5 y 2, y ese resto al final, unidos por comas.
- `K` es el número de la entrada de `ffmpeg` de esa respuesta de impulso: 1 para el primer `reverb`, 2 para el segundo…
  Cada una va con su `-i`, en ese orden, después del WAV. Su ruta es `impulse`, relativa a `effects/`, y no sale de ahí.
- `r` y `N` son la frecuencia y las muestras de la respuesta de impulso
  (`ffprobe -v error -show_entries stream=sample_rate,duration_ts -of csv=p=0 effects/<impulse>`), y
  `P = redondear hacia arriba(N × R / r)`.
- Los números calculados se escriben con 4 decimales como mucho, sin ceros finales.

Qué hace cada uno de los cuatro últimos:

- `saturation`: saturación suave `tanh`. Lo flojo conserva su nivel; los picos se aplastan.
- `chorus`: la voz más una copia retrasada `delayMs`. Con `depth`, ese retardo oscila a `rateHz` hacia abajo desde
  `delayMs` (`depth` 1 son 5 ms). La salida dura `delayMs` más.
- `pitch`: mueve también los formantes. La duración no cambia.
- `reverb`: `dry × voz + wet × (voz convolucionada con la respuesta de impulso)`. La respuesta se usa tal cual está
  grabada, sin normalizar: una fuerte suena fuerte y puede saturar si no sigue un `loudnorm`. Se mezcla a mono y
  admite cualquier frecuencia. La salida dura lo que la voz más la respuesta. Una respuesta de más de 30 s falla.

Comprobado el 2027-01-01 con `ffmpeg` n8.1.2: los tests del generador (`tests/test_effects.py`) pasan estos filtros por
`ffmpeg` y miden el resultado. `afir` necesita una versión con la opción `irnorm`.

### Ejemplo

Esta cadena:

```json
{"name": "demo", "steps": [
  {"type": "highpass", "freqHz": 80},
  {"type": "equalizer", "freqHz": 200, "widthOctaves": 1, "gainDb": 4},
  {"type": "gain", "gainDb": -2},
  {"type": "loudnorm", "targetLufs": -16}
]}
```

se aplica así, desde la carpeta del paquete. Primera pasada, mide:

```sh
ffmpeg -hide_banner -nostdin -i lines/vera/hola.wav \
  -af 'highpass=f=80,equalizer=f=200:width_type=o:w=1:g=4,volume=-2dB,loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json' \
  -f null -
```

Segunda, con los cinco valores que imprime la primera (`input_i`, `input_tp`, `input_lra`, `input_thresh`,
`target_offset`). `SALIDA` es una carpeta tuya, fuera del paquete:

```sh
M=$(ffmpeg -hide_banner -nostdin -i lines/vera/hola.wav \
  -af 'highpass=f=80,equalizer=f=200:width_type=o:w=1:g=4,volume=-2dB,loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json' \
  -f null - 2>&1 | sed -n '/^{/,/^}/p')
v() { echo "$M" | jq -r ".$1"; }
ffmpeg -hide_banner -nostdin -y -i lines/vera/hola.wav \
  -af "highpass=f=80,equalizer=f=200:width_type=o:w=1:g=4,volume=-2dB,loudnorm=I=-16:TP=-1.5:LRA=11:measured_I=$(v input_i):measured_TP=$(v input_tp):measured_LRA=$(v input_lra):measured_thresh=$(v input_thresh):offset=$(v target_offset):linear=true,aresample=24000" \
  -c:a pcm_s16le "$SALIDA/hola.wav"
```

La primera pasada mide solo los pasos hasta `loudnorm` inclusive. Si algún valor sale `inf` o `-inf` (audio mudo), deja
`loudnorm` sin los `measured_*`.

Con `gvoice` instalado, lo mismo en una orden: `gvoice fx apply effects/demo.json lines/vera/hola.wav <salida>.wav`.

### Ejemplo con reverberación

Con `effects/cueva.json` y su respuesta de impulso `effects/ir/cueva.wav`, de 48000 Hz y 24000 muestras (medio
segundo), sobre una voz de 24000 Hz (`r / R` = 2, `P` = 12000):

```json
{"name": "cueva", "steps": [
  {"type": "highpass", "freqHz": 80},
  {"type": "reverb", "impulse": "ir/cueva.wav", "wet": 0.25},
  {"type": "loudnorm", "targetLufs": -16}
]}
```

Las dos pasadas usan el mismo grafo; la segunda añade los valores medidos y el `aresample` final:

```sh
G='highpass=f=80,aresample=24000,apad=pad_len=12000,asplit[d1][w1];[1:a]aresample=24000:ochl=mono:rematrix_maxval=1,volume=2[i1];[w1][i1]afir=irnorm=-1:irfmt=mono,volume=0.25[r1];[d1]volume=1[x1];[x1][r1]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11'
M=$(ffmpeg -hide_banner -nostdin -i lines/vera/hola.wav -i effects/ir/cueva.wav \
  -filter_complex "[0:a]$G:print_format=json[out]" -map '[out]' -f null - 2>&1 | sed -n '/^{/,/^}/p')
v() { echo "$M" | jq -r ".$1"; }
ffmpeg -hide_banner -nostdin -y -i lines/vera/hola.wav -i effects/ir/cueva.wav \
  -filter_complex "[0:a]$G:measured_I=$(v input_i):measured_TP=$(v input_tp):measured_LRA=$(v input_lra):measured_thresh=$(v input_thresh):offset=$(v target_offset):linear=true,aresample=24000[out]" \
  -map '[out]' -c:a pcm_s16le "$SALIDA/hola.wav"
```

## 3. Generar una frase nueva

Necesitas, fuera del paquete:

- `qwentts.cpp` (<https://github.com/ServeurpersoCom/qwentts.cpp>) en el commit de `pack.json` → `engine.commit`,
  compilado según su README. Salen `qwen-tts` (un proceso por frase) y `tts-server` (servidor HTTP).
- El modelo Base de una huella que traiga la voz y el códec, de
  <https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF>: `qwen-talker-<id>-Q8_0.gguf` (`<id>`: `0.6b-base` o
  `1.7b-base`) y `qwen-tokenizer-12hz-Q8_0.gguf`.

Una huella solo vale con su modelo. Comprueba los archivos (`MODELOS` es tu carpeta de modelos), desde el paquete:

```sh
jq -r '.models[] | "\(.sha256)  qwen-talker-\(.id)-Q8_0.gguf"' pack.json | (cd "$MODELOS" && sha256sum -c --ignore-missing -)
jq -r '.codec | "\(.sha256)  qwen-\(.id)-Q8_0.gguf"' pack.json | (cd "$MODELOS" && sha256sum -c -)
```

Un `pack.json` sin `codec` es de un paquete anterior: vuelve a exportarlo.

El idioma (`--lang` o `language`) sale de `locale` en `voice.json`: `es-*` es `Spanish`, `en-*` es `English`. El gallego
(`gl-ES`) no lo habla este motor. La semilla es libre; la misma semilla, texto y dispositivo repiten la toma. El resto
del muestreo, si no se da, es el del motor, que es el que usa el generador por defecto.

`MOTOR` es la carpeta de los binarios. `--device` es `Vulkan0` en una gráfica con Vulkan.

### Con `qwen-tts`

El texto entra por la entrada estándar:

```sh
V=voices/vera
echo 'El puente está cerrado hasta el amanecer.' | "$MOTOR/qwen-tts" \
  --model "$MODELOS/qwen-talker-0.6b-base-Q8_0.gguf" \
  --codec "$MODELOS/qwen-tokenizer-12hz-Q8_0.gguf" \
  --ref-spk $V/prints/0.6b-base.spk --ref-rvq $V/prints/0.6b-base.rvq --ref-text $V/reference.txt \
  --lang Spanish --seed 7 --device Vulkan0 -o "$SALIDA/nueva.wav"
```

`--ref-text` es la **ruta** del archivo, no su texto.

### Con `tts-server`

Carga el modelo una vez: es lo que conviene en un juego. El generador no lo usa; lo de abajo se probó con el commit
`5916bf7`.

```sh
"$MOTOR/tts-server" \
  --model "$MODELOS/qwen-talker-0.6b-base-Q8_0.gguf" \
  --codec "$MODELOS/qwen-tokenizer-12hz-Q8_0.gguf" \
  --device Vulkan0 --port 8765 &
```

Registra la voz (en memoria: hay que repetirlo cada vez que arranca). Aquí `ref_text` sí es el texto:

```sh
V=voices/vera
jq -n --arg name vera --rawfile ref_text $V/reference.txt \
  --arg spk "$(base64 -w0 $V/prints/0.6b-base.spk)" --arg rvq "$(base64 -w0 $V/prints/0.6b-base.rvq)" \
  '{name: $name, ref_text: $ref_text, spk_b64: $spk, rvq_b64: $rvq}' |
  curl -sS --fail-with-body --retry 60 --retry-delay 1 --retry-connrefused \
    -H 'Content-Type: application/json' -d @- http://127.0.0.1:8765/v1/audio/voices
```

Mientras el modelo carga, `curl` avisa de que no conecta y reintenta. Y pide cada frase:

```sh
curl -sS --fail-with-body -H 'Content-Type: application/json' \
  -d '{"input":"El puente está cerrado hasta el amanecer.","voice":"vera","language":"Spanish","response_format":"wav","seed":7}' \
  -o "$SALIDA/nueva-servidor.wav" http://127.0.0.1:8765/v1/audio/speech
```

El WAV sale en seco: aplícale la cadena de la voz como en el punto 2.

## 4. Solo en el navegador: Web Audio

Es una **aproximación**: no suena igual que `ffmpeg`. Si puedes, procesa las frases con `ffmpeg` antes de publicar la
web y sirve el resultado. El navegador tampoco ejecuta el motor: una frase nueva necesita un servidor.

| `type` | En Web Audio |
|---|---|
| `highpass`, `lowpass` | `BiquadFilterNode` del mismo tipo, `Q = -3.01` (en estos dos, `Q` va en dB) |
| `equalizer` | `BiquadFilterNode` `peaking`, `Q = √(2^w) / (2^w − 1)` con `w = widthOctaves` |
| `gain` | `GainNode`, ganancia `10^(gainDb/20)` |
| `saturation` | `WaveShaperNode`; la curva la eliges tú |
| `reverb` | `ConvolverNode` con la respuesta de impulso y `normalize = false`, más dos `GainNode` (`wet`, `dry`) |
| `chorus` | `DelayNode` modulado por un `OscillatorNode`, sumado a la voz; a mano |
| `pitch` | **No hay**: `playbackRate` cambia también la duración |
| `denoise`, `dereverb` | **No hay** |
| `trimSilence` | **No hay nodo**: recortar el `AudioBuffer` a mano |
| `loudnorm` | **No hay**: un compresor no hace lo mismo |

Con `normalize = false`, `decodeAudioData` remuestrea el impulso a la frecuencia del contexto y eso cambia su ganancia
(uno de 24000 Hz en un contexto de 48000 Hz suena unos 6 dB más): multiplica `wet` por `r / ctx.sampleRate`, con `r` la
frecuencia del archivo del impulso.

Para los tres primeros:

```js
function chainNodes(ctx, chain) {
  return chain.steps.map((s) => {
    if (s.type === 'gain') return new GainNode(ctx, { gain: 10 ** (s.gainDb / 20) });
    if (s.type === 'highpass' || s.type === 'lowpass')
      return new BiquadFilterNode(ctx, { type: s.type, frequency: s.freqHz, Q: -3.01 });
    if (s.type === 'equalizer') {
      const k = 2 ** s.widthOctaves;
      return new BiquadFilterNode(ctx, { type: 'peaking', frequency: s.freqHz, gain: s.gainDb, Q: Math.sqrt(k) / (k - 1) });
    }
    throw new Error('sin equivalente directo: ' + s.type);
  });
}

// source: un AudioBufferSourceNode con la frase
function connectChain(ctx, source, chain) {
  chainNodes(ctx, chain).reduce((from, node) => from.connect(node), source).connect(ctx.destination);
}
```

## 5. Niveles de hardware

El reparto previsto por el generador; el juego decide. Medidas en una Steam Deck (2026-10-25).

| Máquina | Qué usar |
|---|---|
| Steam Deck o mínima con Vulkan | `0.6b-base` con `tts-server` cargado durante la partida (unos 1,3 GB; genera en la mitad de lo que dura el audio) |
| Gráfica dedicada de 6 GB o más | `1.7b-base` |
| Sin Vulkan utilizable | Solo las frases pregeneradas. En CPU el motor tarda de 4 a 18 veces la duración del audio |

El plan prevé Kokoro para narrar sin Vulkan, pero **no existe** en el generador ni en el paquete. Usa un modelo solo si
la voz trae su huella (`prints` en `voice.json`).

## 6. Licencia, origen y lo que no va

Origen de cada voz, en su `voice.json`:

- **Hecha desde una muestra humana:** trae `source` y `license`. Respétalos: valen para `reference.wav` y para todo lo
  que se genere con esa voz. El generador guarda lo que se declaró; no lo verifica.
- **Diseñada con el motor:** trae `device` y, si la ficha no cambió después, `designSheet` (la descripción de la voz) y
  `testText`. No trae `license`.

El paquete no incluye licencias, ni el motor, ni los modelos. `qwentts.cpp` es MIT (su `LICENSE`, commit `5916bf7`);
Qwen3-TTS Base se publica como Apache-2.0 (consultado el 2026-11-17, <https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base>).
Revísalas antes de distribuirlos con tu juego.

**Qué puede faltar.** Solo entran las voces y frases con una toma elegida. Al exportar quedan fuera las que el filtro de
calidad bloquea, las frases desfasadas (la voz cambió después) y las voces sin audio de referencia, hechas de un clip sin
licencia declarada o con la muestra sin origen guardado. Los avisos solo los ve quien exporta: **no van en el paquete**.
Si esperabas una voz o una frase y no está, pide la salida de `gvoice pack export`.
