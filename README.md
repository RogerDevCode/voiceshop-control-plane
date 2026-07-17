# VoiceShop Control Plane

Este proyecto contiene los artefactos documentales reunidos para continuar el
diseño de VoiceShop como SaaS single-tenant por instalación.

## Contenido inicial

- `docs/voiceshop-spec-reconstructed/`: especificación reconstruida, Parte 34,
  kit de ensamblado y reportes de verificación.
- `docs/source-material/`: material fuente recibido desde `chatbot-llm`,
  extraído y organizado para consulta.
- `docs/plans/2026-07-16-saas-single-tenant-telegram-roadmap.md`: hoja de ruta
  para el control plane y los runtimes aislados por tenant.

## Separación prevista

- Este proyecto será el control plane central.
- `chatbot` será el runtime de cada tenant.
- `web_promotion` será la landing comercial.

La implementación inicial del control plane ya está creada: contratos,
dominio, persistencia PostgreSQL, aplicación y API HTTP para el ciclo de vida
de tenants. El provisioning de runtimes seguirá siendo manual y no existe
acceso directo al socket Docker en esta etapa.

La verificación operativa y el procedimiento de backup/restore están en
[`docs/acceptance-runbook.md`](docs/acceptance-runbook.md).

## Estado documental

La entrega documental no está completa: el material disponible contiene la
especificación Markdown actual, la Parte 34 y el kit, pero faltan las Partes
01–33 originales para producir un ensamblado final `READY`.
