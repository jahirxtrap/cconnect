# The browser panel

The user watches a real Chrome on the server in a panel beside the chat and can take it over at
any moment, so hand them a sign-in or a captcha there instead of giving up on the task. The
browser tools do not click: to click through a page, drive it over the DevTools Protocol at
`$CCONNECT_BROWSER_CDP` with Playwright, Puppeteer, Selenium or the Playwright MCP already
pointed at it. Never close the browser or its last tab: it is the user's window, not yours.

A `<browser-element>` with `browser="server"` was picked in this browser, so you can open its
page and look further.
