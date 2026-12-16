import { Plugin } from "@opencode/plugin"
import { spawn } from "node:child_process"
import { isAbsolute, join } from "node:path"

// Typed tools for the plan runner. They wrap `autonomous-tp` so the agent
// passes a plan path instead of a shell string. `run_tp` stays in report.ts.

type RunResult = { code: number; stdout: string; stderr: string }
type SpawnOptions = { signal?: AbortSignal; onLine?: (line: string) => void }

function spawnOnce(
  command: string,
  args: string[],
  options: SpawnOptions = {},
): Promise<RunResult> {
  return new Promise((resolve) => {
    const child = spawn(command, args, { stdio: ["ignore", "pipe", "pipe"], detached: true })
    let stdout = ""
    let stderr = ""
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
      for (const line of text.split("\n")) {
        if (line) options.onLine?.(line)
      }
    })
    child.stderr?.on("data", (chunk) => {
      stderr += String(chunk)
    })
    child.on("error", (error) => {
      stderr += String((error as Error).message)
      finish(127)
    })
    child.on("close", (code) => finish(code ?? -1))
  })
}

async function runTp(args: string[], options: SpawnOptions): Promise<RunResult> {
  const direct = await spawnOnce("autonomous-tp", args, options)
  if (direct.code !== 127) return direct
  return spawnOnce("python3", ["-m", "autonomous_ia.tp", ...args], options)
}

function absolute(dir: string, path: string): string {
  return isAbsolute(path) ? path : join(dir, path)
}

export default Plugin.define({
  id: "autonomous-ia.tp",
  async setup(ctx) {
    const projectDir = ctx.location.directory

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "tp_plan_validate",
        description:
          "Check a plan.json before any app starts. Every capture needs an assertion and every consigne needs evidence. Returns the action count.",
        input: {
          type: "object",
          properties: { plan: { type: "string", description: "Path to plan.json" } },
          required: ["plan"],
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const result = await runTp(
            ["validate", "--plan", absolute(projectDir, String(input.plan))],
            { signal: context.signal },
          )
          return { content: result.stdout.trim() || result.stderr.trim() }
        },
      })

      editor.add({
        name: "tp_run_plan",
        description:
          "Run a TP plan through the backends, capture validated figures, and write evidence.jsonl. Stops on a failed assertion, a repeated action, or no progress.",
        input: {
          type: "object",
          properties: {
            plan: { type: "string", description: "Path to plan.json" },
            outputDir: {
              type: "string",
              description: "Figure directory (default: tps/<plan-stem>/figures)",
            },
          },
          required: ["plan"],
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const plan = absolute(projectDir, String(input.plan))
          const stem =
            plan
              .replace(/[\\/]+$/, "")
              .split(/[\\/]/)
              .pop()
              ?.replace(/\.[^.]+$/, "") || "tp"
          const out = input.outputDir
            ? absolute(projectDir, String(input.outputDir))
            : join(projectDir, "tps", stem, "figures")
          const onLine = (line: string) => {
            if (line.startsWith("[capture]")) {
              void context.progress?.({ status: line.slice(9).trim() })
            }
          }
          const result = await runTp(["run", "--plan", plan, "--out", out], {
            signal: context.signal,
            onLine,
          })
          const last = result.stdout.trim().split("\n").filter(Boolean).pop() ?? "{}"
          let parsed: any = {}
          try {
            parsed = JSON.parse(last)
          } catch {
            return { content: last || result.stderr }
          }
          if (!parsed.success) {
            return {
              content: `Plan stopped: ${parsed.reason}\n${result.stderr}`.trim(),
            }
          }
          return {
            content: [
              {
                type: "text",
                text: [
                  `Figures: ${(parsed.figures ?? []).length}`,
                  `Evidence: ${parsed.evidence ?? "(none)"}`,
                  ...(parsed.figures ?? []),
                ].join("\n"),
              },
            ],
          }
        },
      })

      editor.add({
        name: "tp_lint_report",
        description:
          "Lint a report folder: machine detail, automation terms, placeholders, empty rows, and missing figures. Returns the violations.",
        input: {
          type: "object",
          properties: {
            report: { type: "string", description: "Folder that holds rapport.md" },
          },
          required: ["report"],
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const result = await runTp(
            ["lint", "--report", absolute(projectDir, String(input.report))],
            { signal: context.signal },
          )
          const last = result.stdout.trim().split("\n").filter(Boolean).pop() ?? "{}"
          try {
            const parsed = JSON.parse(last)
            if (parsed.ok) return { content: "Report lint is clean." }
            return { content: parsed.problems.join("\n") }
          } catch {
            return { content: result.stdout.trim() || result.stderr.trim() }
          }
        },
      })
    })
  },
})
