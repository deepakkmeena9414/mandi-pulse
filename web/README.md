# Mandi Pulse web shell

The browser floor for JavaScript and offline operation is Chrome 107, Edge 107, Firefox 104 and Safari 16.0 (including iOS 16.0). The Vite build targets these versions. Vite ships `src/service-worker.js` without transpiling it, so write its syntax and API calls for the floor directly.

On a first install, the service worker takes control of the open app after the shell is cached. Lazy screens can then open offline during the same session.

The worker revalidates each shell request and verifies its SHA-256 against the build, including the final Content Security Policy in `index.html`. A failed install discards the candidate shell cache.

Activation keeps the current shell and the immediately preceding active shell for tabs still using its hashed assets. If an older chunk is missing, the worker tries the network and the app offers a reload if the download fails.

The MP-46 review includes 12 production-build screenshots and first-comparison transfer measurements for both languages, both themes, and offline and error journeys. [National picker browser evidence](evidence/national-picker/README.md)

The v10 shell starts in light mode. Settings can save dark mode or match the phone. The national welcome opens in Hindi until a language is chosen. V10 uses system text and local SVG lockups, so the first comparison has no web-font download.

The v10 scenes wait until after paint and until their slots approach the viewport. The worker caches fingerprinted artwork on demand and keeps the previous shell’s copies available to open tabs. Today and Welcome show the regional backdrop at every width. Today waits for the selected comparison to paint. Welcome waits for its sample and uses Madhya Pradesh when the state is unknown. The state-keyed manifest lists each illustration, both photo variants and their credit. About loads the credits on demand. [Regional imagery contract](../docs/regional-imagery.md)
