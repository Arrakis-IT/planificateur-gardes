## Cómo validar los cambios

### Durante el desarrollo (por defecto)
- Ejecuta solo los tests relacionados con lo que cambias (`pytest <ficheros o -k patrón>`), más ruff y mypy.
- No ejecutes la suite completa ni los e2e salvo que te lo pida.
- No esperes al CI después de hacer push: haz push y sigue o termina. Si el CI falla, ya lo veremos.
- No regeneres capturas salvo que te lo pida; si te las pido, solo de las pantallas afectadas.
- Agrupa el trabajo de un encargo en el menor número de commits razonable.

### Antes de desplegar en producción (solo cuando lo pida explícitamente)
Cuando diga «valida para producción» o prepares una release:
- Suite completa, ruff, mypy y pre-commit.
- e2e en Chromium y WebKit.
- Espera a que el CI pase en verde sobre el commit final.
- Comprueba las migraciones (subida y bajada) si hay alguna.
- Capturas de las pantallas afectadas en claro y oscuro, escritorio y móvil.
