
![HTTPedia Logo](/static/httpedia-logo-dark.gif#gh-dark-mode-only)
![HTTPedia Logo](/static/httpedia-logo.gif#gh-light-mode-only)

A lightweight Wikipedia proxy for vintage computers and retro web browsers.

[![Status](https://status.samwarr.dev/api/badge/12/status?=hsfsdfgdfgh)](https://status.samwarr.dev)
[![License](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)
[![Tests](https://github.com/sammothxc/spiderfoot-ng/actions/workflows/tests.yaml/badge.svg)](https://github.com/sammothxc/spiderfoot-ng/actions/workflows/tests.yaml)
[![Docker](https://github.com/sammothxc/httpedia/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/sammothxc/httpedia/actions/workflows/docker-publish.yml)
[![CodeQL](https://github.com/sammothxc/httpedia/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/sammothxc/spiderfoot-ng/actions/workflows/codeql-analysis.yml])

Modern Wikipedia is filled JavaScript, complex CSS, high-resolution images, and it makes use of lots of modern browser features that old machines can't handle.
HTTPedia strips all that away and serves clean HTML 3.2 that works on browsers from the 1990s and earlier.
In addition to cutting down on complexity, HTTPedia is served over HTTP meaning there are no minimum HTTPS or TLS requirements.

Check it out: [http://httpedia.com](http://httpedia.com)<br>
Gopherspace: [gopher://gopher.httpedia.com](gopher://gopher.httpedia.com)

## Features

- No HTTPS required! Works on machines that can't handle modern TLS
- Pure, <a href="https://validator.w3.org/check?uri=http%3A%2F%2Fhttpedia.com%2F">
validated HTML 3.2 output</a> (no JavaScript or CSS)<br>
- All images converted to GIFs for compatibility<br>
- Light and dark modes<br>
- Option to load one, all, or disable images entirely<br>
- Works on Netscape, Mosaic, early IE, text browsers, even [ELKSWeb](https://github.com/l00nix/ELKSWeb) on an 8088!<br>
- Also served over Gopher, for clients that predate the web


## Compatibility

Tested and working on:

- [ELKSWeb](https://github.com/l00nix/ELKSWeb)
- [Microweb](https://github.com/jhhoward/MicroWeb)
- [Netscape Navigator 2.0+](https://oldweb.today/?browser=ns3-mac#http://httpedia.com/)
- [Mosaic 2+](https://oldweb.today/?browser=nm3-mac#http://httpedia.com/)
- [Internet Explorer 3.0+](https://oldweb.today/?browser=ie5#http://httpedia.com/)
- Lynx and other text browsers
- Basically anything that can render HTML


## How It Works

1. User requests an article
2. HTTPedia fetches the page from Wikipedia
3. HTML is parsed and stripped down to essential content
4. Images are fetched and converted to GIF
5. Pure HTML 3.2 is returned to the user

All processing happens server-side, so the client just receives simple, lightweight HTML.


## Gopher

HTTPedia also speaks Gopher (RFC 1436), so clients like Lagrange (my personal choice), TurboGopher, Lynx, and old Netscape/Mosaic builds can browse
Wikipedia from gopherspace. Search from the main menu; each article comes back as a menu with its text, links to
every article it references, and its images as GIFs, plus a plain text version for saving.
Text is folded down to plain ASCII, so vintage clients don't get UTF-8 garbage.

## Rate Limits

To protect both the server and Wikipedia's API:

- General requests: 2 per second per IP
- Image requests: 5 per second per IP
- Gopher requests: bursts of 50, then 10 per second per IP (behind a TCP tunnel, that's shared by every client)


## Contributing

Found a bug? Have a feature request? Want to improve compatibility with an obscure browser?

[Open an issue](https://github.com/sammothxc/httpedia/issues) or submit a pull request!


## Support

If HTTPedia felt like a blast from the past on your vintage hardware, consider supporting the project and others like it :<zero-width space>)

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/V7V81SAPLN)

Donations go toward server hosting costs, and hopefully more projects like this one.


## License

GNU General Public License v3.0, see [LICENSE](LICENSE) for details.


## Acknowledgments

- Content sourced from [Wikipedia](https://www.wikipedia.org/) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
- Inspired by [FrogFind](http://frogfind.com) and [68k.news](http://68k.news), go check them out!

