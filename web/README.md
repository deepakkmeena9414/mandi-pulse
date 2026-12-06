# Mandi Pulse web shell

On a first install, the service worker takes control of the open app after the shell is cached. Lazy screens can then open offline during the same session.

The worker revalidates each shell request and verifies its SHA-256 against the build, including the final Content Security Policy in `index.html`. A failed install discards the candidate shell cache.

Activation keeps the current shell and the immediately preceding active shell for tabs still using its hashed assets. If an older chunk is missing, the worker tries the network and the app offers a reload if the download fails.
