# local-vision-mcp in plain terms

**[local-vision-mcp](https://github.com/Overhere01/local-vision-mcp) gives an AI assistant a careful pair of eyes that runs on your own Mac.** You ask "how many people are in this photo?", and a small program on your computer finds each person, draws a box around them and counts the boxes. The assistant then answers from that count.

## Why it's useful

- **Counting:** AI assistants can describe a photo well, but they often guess at numbers. This tool is built specifically to find and count things.
- **Privacy:** The photo isn't uploaded. The assistant gets only the results, such as "4 people, 1 bus", and where each one is in the picture. Those results may still go to an AI in the cloud.

## How it works

1. You tell the assistant where the photo is on your Mac.
2. The assistant passes that location to the tool.
3. The tool finds the objects and notes how sure it is about each one.
4. The assistant answers you. The Claude Desktop app also shows the photo with the boxes drawn on it, plus a slider for how sure the tool must be before it counts something.

The "MCP" in the name is a standard way to plug extra tools into an AI assistant, a bit like a USB port.

## What you need

| | Minimum |
|---|---|
| **Computer** | Mac with an Apple chip (M1 or later). Intel Macs aren't supported, and the project is built for Macs, not Windows or Linux |
| **macOS** | 15 Sequoia or newer |
| **Memory** | 8 GB should be enough, and 16 GB is more comfortable (estimate) |
| **Free disk space** | About 2 GB (estimate), including the 113 MB detection model |
| **Graphics card** | Nothing extra |
| **Internet** | For setup only, though your AI assistant may still need a connection |

To check your Mac, open the Apple menu and choose **About This Mac**. Setup takes a few typed commands.

**Speed:** The author reports about 0.017 seconds per photo on an M5 Pro, after a slower first photo. Older Macs will take longer.

## What it can't do

- It recognizes only 80 everyday things, such as people, cars, dogs, chairs and bottles. It misses or mislabels anything else.
- Counts are estimates. It can miss small, hidden or crowded objects, and it sometimes counts one twice.
- It can't keep a photo private if you paste it into the chat, because that sends it to the assistant. Give the photo's location on your Mac instead.

**Example:** For a photo of a parking lot, you could ask "how many cars are here?" and check the boxes yourself. It couldn't tell you the make of each car or read the license plates.

---

*Based on the project's README, main program and dependency files, read on December 31, 2026. The project states the Apple chip requirement. The macOS version comes from the components it installs. Its speed, accuracy and privacy claims haven't been tested.*
