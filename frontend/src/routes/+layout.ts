// The app is a client-rendered SPA on top of the FastAPI backend. Keeping SSR
// off avoids leaking session state into server-rendered HTML and makes the
// same build work locally and on serverless hosts.
export const ssr = false;
export const prerender = false;
