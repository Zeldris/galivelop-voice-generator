# gw-orchestrate-dealer — notas del proyecto

Con el árbol de trabajo compartido (retro 2026-12-05 B5, P3):

- Un commit por encargo.
- El subagente corre sus tests en primer plano e informa una sola vez, al acabar.
- La principal espera ese informe; el aviso del subagente basta para saber que subió.
