# VoiceShop Control Plane

Este proyecto contiene los artefactos documentales reunidos para continuar el
diseño de VoiceShop como SaaS single-tenant por instalación.

## Contenido inicial

- `docs/voiceshop-spec-reconstructed/`: especificación reconstruida, Parte 34,
  kit de ensamblado y reportes de verificación.
- `docs/source-material/`: archivos ZIP originales recibidos desde
  `chatbot-llm`, conservados como material fuente.
- `docs/plans/2026-07-16-saas-single-tenant-telegram-roadmap.md`: hoja de ruta
  para el control plane y los runtimes aislados por tenant.

## Separación prevista

- Este proyecto será el control plane central.
- `chatbot` será el runtime de cada tenant.
- `web_promotion` será la landing comercial.

La implementación todavía no está creada aquí. El siguiente trabajo debe
comenzar por el control plane: registro, activación, suspensión y
`decommissioned` de tenants, usando claves iniciales de un solo uso y sin
acceso directo al socket Docker en la primera etapa.

## Estado documental

La entrega documental no está completa: el material disponible contiene la
especificación Markdown actual, la Parte 34 y el kit, pero faltan las Partes
01–33 originales para producir un ensamblado final `READY`.
