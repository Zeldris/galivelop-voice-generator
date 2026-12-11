# Cotovía en la Deck (paso P4 de 0.5.0, 2026-12-10)

## Instalación (sin `sudo`, dentro del Flatpak)

Cotovía 0.5, GPL-3.0+, de [SourceForge](https://sourceforge.net/projects/cotovia/files/Debian%20packages/). Solo
proceso externo: no se copia ni se enlaza nada en el repo. El binario amd64 resuelve todas sus bibliotecas en el
SDK del Flatpak, así que corre dentro (sin `flatpak-spawn`). Ocupa 34 MB con las descargas.

```sh
D=~/.local/share/galivelop-voice/engine/cotovia
mkdir -p "$D/dl" "$D/root" && cd "$D/dl"
for f in cotovia_0.5_amd64.deb cotovia-lang-gl_0.5_all.deb; do
  curl -sSL -o "$f" "https://sourceforge.net/projects/cotovia/files/Debian%20packages/$f/download"
done
sha256sum -c <<'SUMS'
9a0bde179c9db43331d29ca651719a6e157ca81c65648b088f97a6204d6facfe  cotovia_0.5_amd64.deb
262bdff931d087e82507c3e8747a41a82e9d1065e27c8f92ec9577084cc30eda  cotovia-lang-gl_0.5_all.deb
SUMS
for f in *.deb; do t=$(mktemp -d) && (cd "$t" && ar x "$D/dl/$f" && tar -xf data.tar.gz -C "$D/root") && rm -r "$t"; done
```

## Medido

- Orden: `cotovia -D <root>/usr/share/cotovia/data -i entrada -t0 -W -S`; entrada y salida en latin-1. `-W` da
  `grafía<TAB>fonemas` por palabra, y la puntuación sin fonemas. Los números salen expandidos.
- Velocidad: 5.200 palabras en 13 ms; los 77 textos de las tandas gallegas del Portal (5.688 palabras), uno por
  proceso, en 0,64 s. Sin símbolos fuera del mapa ni caracteres fuera de latin-1.
- Alfabeto (SAMPA propio, `^` tras la vocal tónica): `a e E i o O u j w p b B t d D k g G f T s S x tS m n N J l L r
  rr Z`. El mapa a IPA está en `gvoice/cotovia.py` (`B D G` se pliegan en /b d ɡ/; `Z` es /ʎ/ si la palabra lleva
  `ll` y /ʝ/ si no).

## Límites que hereda la comparación (P7)

- Los extranjerismos se leen a la gallega (`GitHub` → /xitub/, `Steam` → /esteam/): darán avisos falsos hasta tener
  lista de excepciones.
- La `u` de `gü`/`gu`+a sale como /u/ o /w/ (`pingüín` → /piŋɡuin/) y la regla `gl-gu-dieresis` espera `ɡw`; `ks` y
  `ou` son dos fonemas aquí y una unidad en las reglas.
- Vocales abiertas: pocas (27 /ɔ/ y 10 /ɛ/ en las tandas); da igual en modo normal, que las funde. Antes de usar el
  modo estricto, comprobarlas de oído.

## Epitran, descartado como contraste

Epitran 1.36.0 trae `glg-Latn`, pero no se instala aquí (`editdistance` sin rueda para Python 3.13 ni 3.14 y sin
compilador) y sus dos archivos de datos bastan para descartarlo: sin léxico ni números, solo abre las vocales con
tilde y reduce las finales como en portugués.
