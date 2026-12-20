# Document Assessment frontend

## Backend URL

The frontend calls the backend at `VITE_API_BASE_URL`, read at build time
(see `src/config/api.js`). If it is unset, it uses
`https://rag-document-assessment.onrender.com`. To change it locally, copy
`.env.example` to `.env.local`. On Render, add `VITE_API_BASE_URL` under the
static site's **Environment** settings and redeploy.

## Deploying on Render (static site)

- Root directory: `frontend`
- Build command: `npm ci && npm run build`
- Publish directory: `dist`
- **Redirects/Rewrites**: add one rule so routes such as `/documents` load when
  opened directly or refreshed:

  | Source | Destination   | Action  |
  |--------|---------------|---------|
  | `/*`   | `/index.html` | Rewrite |

  Real files (JS, CSS, images) are still served first; Render only applies the
  rule when no file exists at the path.

# React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and Oxlint's TypeScript related rules in your project.
