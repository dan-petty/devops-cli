# Design: #11799

- **The endpoint drops the lines, and the client does not cut the text.** The server knows both streams, and the client gets one text. A client that takes the first JSON value of a text would also accept a cut answer.
- **Both parts are needed.** Without `-W ignore`, the warning stands before the error of a command that fails. Without the second part, a log line of a search with a missing tier breaks the answer again, exactly when the answer must say what is missing.
- **`-W` and not `PYTHONWARNINGS`.** A child of the child, such as a test run, does not get the option.
