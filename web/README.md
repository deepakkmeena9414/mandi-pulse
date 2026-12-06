# Mandi Pulse web shell

The browser floor for JavaScript and offline operation is Chrome 107, Edge 107, Firefox 104 and Safari 16.0 (including iOS 16.0). The Vite build targets these versions. Vite ships `src/service-worker.js` without transpiling it, so write its syntax and API calls for the floor directly.

On a first install, the service worker takes control of the open app after the shell is cached. Lazy screens can then open offline during the same session.

The worker revalidates each shell request and verifies its SHA-256 against the build, including the final Content Security Policy in `index.html`. A failed install discards the candidate shell cache.

Activation keeps the current shell and the immediately preceding active shell for tabs still using its hashed assets. If an older chunk is missing, the worker tries the network and the app offers a reload if the download fails.

The MP-46 review includes 12 production-build screenshots and first-comparison transfer measurements for both languages, both themes, and offline and error journeys. [National picker browser evidence](evidence/national-picker/README.md)
