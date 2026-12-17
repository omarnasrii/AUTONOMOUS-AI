import { Plugin } from "@opencode/plugin"
import { spawn } from "node:child_process"
import { isAbsolute, join } from "node:path"

// Unified agent-facing tools: doctor, task conductor, and status.
// They wrap the same `autonomous` CLI commands.

type RunResult = { code: number; stdout: string; stderr: string }
type SpawnOptions = { signal?: AbortSignal; onLine?: (line: string) => void }

function spawnOnce(command: string, args: string[], options: SpawnOptions = {}): Promise<RunResult> {
  return new Promise((resolve) => {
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

async function runAutonomous(tool: string, args: string[], options: SpawnOptions): Promise<RunResult> {
  const direct = await spawnOnce("autonomous", [tool, ...args], options)
  if (direct.code !== 127) return direct
  const module = tool === "task" || tool === "status" ? "conductor" : "doctor"
  const moduleArgs = tool === "status" ? ["status", ...args] : args
  return spawnOnce("python3", ["-m", `autonomous_ia.${module}`, ...moduleArgs], options)
}

function absolute(dir: string, path: string): string {
  return isAbsolute(path) ? path : join(dir, path)
}

function lastJson(stdout: string): string {
  const lines = stdout.trim().split("\n").filter(Boolean)
  const last = lines.pop() ?? "{}"
  try {
    return JSON.stringify(JSON.parse(last), null, 2)
  } catch {
    return last
  }
}

export default Plugin.define({
  id: "autonomous-ia.conductor",
  async setup(ctx) {
    const projectDir = ctx.location.directory

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "autonomous_task",
        description:
          "Run or resume the whole TP workflow for a report folder. It checks the plan, opens the app, captures figures, writes evidence, authors the report, lints it, and builds PDF and DOCX. Returns a JSON state with stage and next action. Call this first for any report request instead of naming commands.",
        input: {
          type: "object",
          properties: {
            report: { type: "string", description: "Report folder, for example tps/tp3" },
            plan: { type: "string", description: "Plan path (default: <report>/plan.json)" },
            goal: { type: "string", description: "Short plain-language goal" },
            outputDir: { type: "string", description: "PDF and DOCX folder (default: ./output)" },
            allowDestructive: { type: "boolean", description: "Allow destructive actions in the plan" },
          },
          required: ["report"],
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const report = absolute(projectDir, String(input.report))
          const args: string[] = ["--report", report]
          if (input.plan) args.push("--plan", absolute(projectDir, String(input.plan)))
          if (input.goal) args.push("--goal", String(input.goal))
          if (input.outputDir) args.push("--output-dir", absolute(projectDir, String(input.outputDir)))
          if (input.allowDestructive) args.push("--allow-destructive")
          const result = await runAutonomous("task", args, {
            signal: context.signal,
            onLine: (line) => {
              if (line.startsWith("[status]")) {
                void context.progress?.({ status: line.slice(8).trim() })
              }
            },
          })
          return { content: lastJson(result.stdout) || result.stderr }
        },
      })

      editor.add({
        name: "autonomous_doctor",
        description:
          "Check the desktop tools, backends, accessibility, cheatsheet, input files, lock, and overlay before an automation run. Pass plan to check the exact app facts and window titles a plan needs. Returns JSON checks with fixes.",
        input: {
          type: "object",
          properties: {
            plan: { type: "string", description: "Plan path (default: no plan check)" },
          },
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const args: string[] = []
          if (input.plan) args.push("--plan", absolute(projectDir, String(input.plan)))
          const result = await runAutonomous("doctor", args, { signal: context.signal })
          return { content: result.stdout.trim() || result.stderr }
        },
      })

      editor.add({
        name: "autonomous_status",
        description:
          "Show the saved task state and the next action for a report folder.",
        input: {
          type: "object",
          properties: {
            report: { type: "string", description: "Report folder" },
          },
          required: ["report"],
          additionalProperties: false,
        },
        options: { codemode: true },
        execute: async (input: any, context: any) => {
          const report = absolute(projectDir, String(input.report))
          const result = await runAutonomous("status", ["--report", report], { signal: context.signal })
          return { content: result.stdout.trim() || result.stderr }
        },
      })
    })
  },
})
