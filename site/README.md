# Local preview

From the repository root, run `python3 -m http.server 8000`, then open `http://localhost:8000/site/`. The site uses relative links to files at the repository root. Publishing through GitHub Pages requires serving the repository root, for example with a Pages workflow that uploads the complete checkout. No workflow or deployment is enabled here.
