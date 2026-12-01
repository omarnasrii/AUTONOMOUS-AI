import { Plugin } from "@opencode/plugin"
import { spawn } from "node:child_process"
import { join } from "node:path"

// One native tool for the TP pipeline. It wraps the `autonomous-run-tp`
// console command so the agent calls a typed tool instead of a shell string.

type RunResult = { code: number; stdout: string; stderr: string }

type SpawnOptions = {
  signal?: AbortSignal
  onLine?: (line: string) => void
}

function spawnOnce(command: string, args: string[], options: SpawnOptions = {}): Promise<RunResult> {
  return new Promise((resolve) => {
    // detached makes the child a process-group leader, so abort can close the
    // apps it opened as well.
    const child = spawn(command, args, { stdio: ["ignore", "pipe", "pipe"], detached: true })
    let stdout = ""
    let stderr = ""
    let buffer = ""
    let settled = false

    const finish = (code: number) => {
      if (settled) return
      settled = true
      options.signal?.removeEventListener("abort", onAbort)
      resolve({ code, stdout, stderr })
    }

    const onAbort = () => {
      try {
        if (child.pid) process.kill(-child.pid, "SIGTERM")
        else child.kill()
      } catch {
        child.kill()
      }
    }
    options.signal?.addEventListener("abort", onAbort, { once: true })

    child.stdout?.on("data", (chunk) => {
      const text = String(chunk)
      stdout += text
      buffer += text
      let index: number
      while ((index = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, index)
        buffer = buffer.slice(index + 1)
        options.onLine?.(line)
      }
    })
    child.stderr?.on("data", (chunk) => {
      stderr += String(chunk)
    })
    child.on("error", (error) => {
      stderr += String((error as Error).message)
      finish(127)
    })
    child.on("close", (code) => {
      if (buffer) options.onLine?.(buffer)
      finish(code ?? -1)
    })
  })
}

async function runTp(args: string[], options: SpawnOptions): Promise<RunResult> {
  const direct = await spawnOnce("autonomous-run-tp", args, options)
  if (direct.code !== 127) return direct
  // Fallback when the console script is not on the server's PATH.
  return spawnOnce("python3", ["-m", "autonomous_ia.run_tp", ...args], options)
}

export default Plugin.define({
  id: "autonomous-ia.report",
  async setup(ctx) {
    // The server's working directory is not the project. Pin both folders to
    // the project location so files never land in the home directory.
    const projectDir = ctx.location.directory

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "run_tp",
        description:
          "Create a school TP report end to end. Writes the report source, launches each app, captures screenshots (validated on request), then builds the PDF and DOCX into ./output/, named after the title. Returns the output paths.",
        input: {
          type: "object",
          properties: {
            title: { type: "string", description: "Report title" },
            description: { type: "string", description: "Objective of the TP" },
            steps: {
              type: "array",
              description:
                "Ordered automation steps. Each item has an app and an action: open, capture, execute (shell cmd), or wait.",
              items: { type: "object", additionalProperties: true },
            },
            validate: {
              type: "boolean",
              description: "Validate every screenshot for errors (OCR) and retry after each auto-fix",
            },
            dryRun: {
              type: "boolean",
              description: "Write the report source and return the generated capture script. Run nothing.",
            },
            outputDir: {
              type: "string",
              description: "Where to write the PDF and DOCX (default: ./output/)",
            },
          },
          required: ["title"],
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const args: string[] = ["--title", String(input.title)]
          if (input.description) args.push("--desc", String(input.description))
          if (Array.isArray(input.steps) && input.steps.length > 0) {
            args.push("--steps", JSON.stringify(input.steps))
          }
          if (input.validate) args.push("--validate")
          if (input.dryRun) args.push("--dry-run")
          args.push("--work-dir", join(projectDir, "tps"))
          args.push("--output-dir", input.outputDir ? String(input.outputDir) : join(projectDir, "output"))

          const onLine = (line: string) => {
            if (line.startsWith("[step]")) {
              void context.progress?.({ status: line.slice(6).trim() })
            }
          }

          const result = await runTp(args, { signal: context.signal, onLine })
          const lastLine = result.stdout.trim().split("\n").filter(Boolean).pop() ?? "{}"

          if (result.code === 127) {
            return {
              content: `Could not run the toolkit. Install it first: pip install -e .\n${result.stderr}`,
            }
          }
          if (result.code !== 0) {
            return {
              content: `run-tp failed with exit code ${result.code}.\n${result.stderr || lastLine}`,
            }
          }

          let parsed: any = {}
          try {
            parsed = JSON.parse(lastLine)
          } catch {
            return { content: lastLine }
          }

          if (parsed.dry_run) {
            return {
              content: [
                {
                  type: "text",
                  text: `Dry run. Source written to ${parsed.report_dir}\n\n${parsed.capture_script ?? ""}`,
                },
              ],
            }
          }

          const summary = [
            `Report: ${parsed.title ?? input.title}`,
            `PDF: ${parsed.pdf ?? "(none)"}`,
            `DOCX: ${parsed.docx ?? "(none)"}`,
            `Figures: ${(parsed.figures ?? []).length}`,
            parsed.warnings && parsed.warnings.length > 0
              ? `Warnings: ${parsed.warnings.join("; ")}`
              : null,
          ]
            .filter(Boolean)
            .join("\n")

          const content: any[] = [{ type: "text", text: summary }]
          if (parsed.pdf) {
            content.push({
              type: "file",
              uri: parsed.pdf,
              mime: "application/pdf",
              name: `${parsed.title ?? input.title}.pdf`,
            })
          }
          return { content }
        },
      })
    })
  },
})
