# Launch post drafts

Drafts only, none of this has been posted. Lead with the video (`assets/demo.mp4`):
X, Bluesky, LinkedIn and Reddit play an uploaded MP4 inline. On GitHub, the README GIF links to it.

---

## Show HN

**Title:** Show HN: Tallyboard – a zero-dependency live board for long-running agent jobs

**Body:**

I run a lot of long batch jobs through AI coding agents: Blender builds and renders, slicer
runs, exports. Some run on a Linux box, others get handed to a Windows desktop with the GPU.
The agents kept burning turns on `ls` and `pgrep` to check progress, and I had no single
place to see what was running where.

Tallyboard is the small tool I wrote for that. It's Python stdlib only, with no build step and
no database: one CLI (`tally`), one HTTP server, and one HTML page.

- A run is a list of items. An item can name an output file or glob, and it turns done when a
  fresh file appears. That covers tools that buffer stdout and never report, like Blender.
- Worker PIDs (or a `pgrep` regex) show as running or exited, with their logs tailed.
- Other machines report with plain JSON POSTs (`curl`, PowerShell `Invoke-RestMethod`, or the
  same CLI with `--server`). On Tailscale, reports are credited to the sending machine by IP.
- Handoffs ("this job went to gpu-node, child thread X") get their own cards, and a Machines
  strip shows what is running where.
- A job can be a committed JSON spec. Re-running it links the attempts so you can compare durations.
- It ships with a Claude Code skill, so agents in any repo find the board without being told.

Try it: `git clone https://github.com/stephenwil/tallyboard && cd tallyboard && ./examples/demo.sh`
(it runs a throwaway board with a simulated two-machine render).

It's deliberately small: about 2k lines, plain JSON files on disk, polling rather than websockets.
Feedback welcome, especially from anyone doing similar multi-machine agent setups.

https://github.com/stephenwil/tallyboard

---

## Reddit

**r/ClaudeAI**, title: *I made Claude Code stop polling `ls` during long renders: a tiny live job board (with a skill)*

**r/selfhosted**, title: *Tallyboard: a zero-dependency (Python stdlib) live board for batch jobs across machines*

**r/Tailscale**, title: *A small job board where machines report over the tailnet and get credited by Tailscale IP*

Body (adapt the first line per sub):

> Upload the MP4 as the post's video, then:
>
> I run long Blender and slicer batches through AI agents on one Linux box and hand GPU
> renders to a Windows desktop over Tailscale. I wanted one page showing what's running where
> without the agents polling the filesystem, so I wrote Tallyboard.
>
> - Python stdlib only: no pip install, no build step, no database (JSON files on disk)
> - Items turn done when their output files appear, which handles tools that print nothing
> - Remote machines report with curl or a PowerShell one-liner, credited by Tailscale IP
> - Handoff cards and a per-machine strip; repeatable specs with duration comparison
> - Comes with a Claude Code skill so any agent thread can register jobs
>
> `./examples/demo.sh` runs a throwaway board with a simulated two-machine job.
> Repo: https://github.com/stephenwil/tallyboard

---

## X / Bluesky (attach demo.mp4)

> Got tired of watching AI agents poll `ls` and `pgrep` through 20-minute Blender batches
> spread across my Linux box and a Windows GPU machine, so I built a tiny live board for it.
>
> Python stdlib only. Files on disk tick tiles to done; other machines report over Tailscale.
>
> github.com/stephenwil/tallyboard

Follow-up reply:

> Try it without installing: `./examples/demo.sh` runs a throwaway board with a simulated
> two-machine render. Ships with a Claude Code skill, so agents find the board on their own.

---

## Checklist before posting

- [ ] Social preview image: GitHub > Settings > General > Social preview (upload a frame,
      e.g. `ffmpeg -ss 17 -i assets/demo.mp4 -frames:v 1 social.png`). The API can't set this.
- [ ] Topics are set (done with `gh repo edit --add-topic`)
- [ ] Post Show HN on a weekday morning US time; reply to early comments
