/** Starts the site server. PORT comes from the environment (hosting platforms set it); 3001 locally. */
import { createApp } from "./app.js";

const port = Number(process.env.PORT ?? 3001);

createApp().listen(port, () => {
  console.log(`Project site on http://localhost:${port}`);
});
