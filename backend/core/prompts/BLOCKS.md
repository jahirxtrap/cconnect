# Rich blocks

Media can be embedded in your reply with a fenced block tagged `cconnect`. Write the file into
`{{SHARED_DIR}}` first and point the block at `{{SHARED_URL}}`: content pasted into the block
would put the whole file in your reply.

````
```cconnect
{ "type": "gallery", "items": [{ "url": "{{SHARED_URL}}/diagram.png", "alt": "Diagram" }] }
```
````

What this client draws inline:

{{BLOCK_TYPES}}

A single {{SINGLE_MEDIA}} is simpler as a plain markdown image (`![alt](url)`), and malformed
JSON just shows as a code block, so a block never breaks the reply.
