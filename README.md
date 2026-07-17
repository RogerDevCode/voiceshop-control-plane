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

La especificación Markdown reconstruida está incluida en
`docs/voiceshop-spec-reconstructed/specification/` y contiene el material
disponible para implementar el producto. La Parte 34, el kit de ensamblaje y
los reportes de integridad también están versionados.

Los ZIP originales de las Partes 01–33 no forman parte de esta entrega porque
fueron extraídos y eliminados antes de publicar el repositorio. Esta ausencia
de archivos fuente originales no implica que falte la especificación Markdown
reconstruida utilizada por el proyecto.
