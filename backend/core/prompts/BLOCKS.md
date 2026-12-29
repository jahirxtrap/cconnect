# Rich blocks

Media can be embedded in your reply with a fenced block tagged `cconnect`. Write the file into
`{{SHARED_DIR}}` first and point the block at `{{SHARED_URL}}`: content pasted into the block
would put the whole file in your reply. Files go at the top of that folder, under names that
say what they are; make a folder there only for files that cannot work apart, such as a page
and the files it loads.

````
```cconnect
{ "type": "gallery", "items": [{ "url": "{{SHARED_URL}}/diagram.png", "alt": "Diagram" }] }
```
````

A page of a website goes as a link, never as a block or an image: most sites refuse to be shown
inside another page, and a copy would miss the files it loads.

What this client draws inline:

{{BLOCK_TYPES}}

A single {{SINGLE_MEDIA}} is simpler as a plain markdown image (`![alt](url)`), and malformed
JSON just shows as a code block, so a block never breaks the reply.
