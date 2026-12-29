# Rewrite plan: AUTONOMOUS_IA as desktop tools for OpenCode

## Goal
OpenCode does all the thinking. This repo only gives it fast, reliable tools to see
and control a KDE Wayland desktop, for any app, through a local MCP server.

## Rules for the agent
- Work on a new branch, `rewrite`. Do one phase at a time, then stop and wait for my approval.
- This plan replaces the workflow in `AGENTS.md`. Do not use the old conductor or planner.
- Confirm each suspected bug below before relying on it. Say so if one is wrong.
- No internal LLM calls, plan files, or app-specific adapters.
- Never report something as working unless it ran on the real desktop. Unit tests with mocks are not enough.
- Ask before adding a large dependency or deleting code.

## Suspected bugs (from reading the code, not reproduced)
1. `backends/pixel.py`: screenshots are of the active window, but clicks use screen coordinates.
2. `focus_window` can report success when no window matched.
3. Screenshots are taken before the screen has settled.
4. `control.goto` is slow and returns success even when the pointer missed.
5. Loop detection resets each planner turn, and any pixel change counts as progress.

## Target tools
| Tool | Behaviour |
|---|---|
| `screenshot` | Full screen or one window. Returns MCP image content, not only a file path. |
| `click` | Left, right, double, or drag, at coordinates from a given screenshot. |
| `type` | Text (including French accents) and key combinations. |
| `scroll` | At a given point. |
| `windows` | List, focus, launch. Fails clearly when nothing matches. |
| `wait` | Until the screen changes or settles, always with a time limit. |

Every screenshot has an ID and records its offset and scale. Actions take that ID, so the
server converts coordinates itself. Every action returns a new screenshot.

## Phase 0: check the ground
- Record the Plasma version, monitor layout, display scaling, and OpenCode version.
- Confirm that the chosen OpenCode model accepts images returned by an MCP tool.
- Prototype XDG portal ScreenCast + RemoteDesktop in one session, with absolute pointer
  motion and a saved restore token. If it fails, report why and propose a fallback.

**Done when:** a test image from an MCP tool is described correctly by the model, and
one absolute pointer move lands on a known point.

## Phase 1: see and click
- New small package with `screenshot` and `click`.
- Add a test window with targets in the corners and centre.
- Register the server in the OpenCode config. Check the config format for the installed
  version first, since V1 and V2 differ.

**Done when:** 50 of 50 clicks hit targets, at 100% scaling and at my normal scaling,
and on each monitor if there are several.

## Phase 2: the remaining tools
- Add `type`, `scroll`, drag, `windows`, and `wait`.
- After an action, wait until the screen is stable, with a maximum of about 3 seconds.
  Ignore tiny changes such as a blinking cursor.

**Done when:** no call can hang, and each tool works in a Qt app, a browser, and a terminal.

## Phase 3: safety and loops
- Keep the stop file and the single-run desktop lock. Release held keys and buttons on stop.
- After the same action has no visible effect 3 times, return an error telling the agent
  to try another approach.
- Set OpenCode to ask permission for actions until I decide otherwise. Note that a raw
  click cannot be reliably classified as destructive.

**Done when:** the stop file halts a run, and a forced loop is caught.

## Phase 4: real tasks
- I will give 5 tasks I actually want done. Log each tool call, its duration, and its result.
- Fix failures in the tools, not with per-app special cases.

**Done when:** at least 4 of 5 finish without my help.

## Phase 5: clean up
- Remove the planner, conductor, controller, plan runner, `run-tp`, app adapters, and old plugins.
- Keep the PDF/DOCX builder as an optional, separate command.
- Rewrite `AGENTS.md` and `README.md` to be short and match the new tools.
- Remove tests and CI checks that only served the deleted code.

## My 5 test tasks (fill in before Phase 4)
1.
2.
3.
4.
5.
