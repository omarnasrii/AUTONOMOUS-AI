# API Reference

The package exposes its logic as importable functions. The console commands in
`autonomous_ia.cli` call the same functions.

## Report

::: autonomous_ia.report
    options:
      members:
        - build_html
        - convert
        - main

## Screenshots

::: autonomous_ia.screenshot
    options:
      members:
        - shot
        - find_window
        - find_window_and_crop
        - capture_fullscreen
        - crop_image
        - validate_image_file
        - check_screenshot_ocr

## Pointer control

::: autonomous_ia.control
    options:
      members:
        - goto
        - move
        - click
        - cursor_pos

## Report folder build

::: autonomous_ia.build_report
    options:
      members:
        - build
        - dedupe
        - recompress

## New report

::: autonomous_ia.new_report
    options:
      members:
        - slugify
        - main

## Run TP (full automation)

::: autonomous_ia.run_tp
    options:
      members:
        - run_tp
        - generate_report_md
        - generate_capture_sh
        - main

## TP plan runner

::: autonomous_ia.tp
    options:
      members:
        - plan_actions
        - app_config
        - build_backends
        - run_plan
        - main

## Plan schema

::: autonomous_ia.plan
    options:
      members:
        - Assertion
        - Step
        - Consigne
        - TpPlan
        - validate_plan
        - load_plan
        - dump_plan

## Session and controller

::: autonomous_ia.session
    options:
      members:
        - Session

::: autonomous_ia.controller
    options:
      members:
        - Budget
        - Controller
        - StepResult
        - RunResult

## Conductor, doctor, and status

::: autonomous_ia.conductor
    options:
      members:
        - task
        - show_status
        - main
        - status_main

::: autonomous_ia.doctor
    options:
      members:
        - doctor
        - main

::: autonomous_ia.registry
    options:
      members:
        - TOOLS
        - main

::: autonomous_ia.lifecycle
    options:
      members:
        - adapter_app
        - app_is_open
        - ensure_open
        - close

::: autonomous_ia.lock
    options:
      members:
        - desktop_lock
        - DesktopBusy

::: autonomous_ia.status
    options:
      members:
        - update
        - read
        - ensure_overlay
        - hide_for_capture
        - action_phrase

## Safety, stop, and redaction

::: autonomous_ia.stop
    options:
      members:
        - StopGuard
        - install_signal_handlers
        - restore_signal_handlers
        - default_stop_file

::: autonomous_ia.safety
    options:
      members:
        - is_destructive

::: autonomous_ia.redact
    options:
      members:
        - redact
        - secrets_from_env

::: autonomous_ia.errors
    options:
      members:
        - ToolError
        - CaptureError
        - PointerError
        - ValidationError
        - StopError

## Model providers and planner

::: autonomous_ia.providers
    options:
      members:
        - Config
        - config_from_env
        - chat

::: autonomous_ia.planner
    options:
      members:
        - PlanResult
        - run_goal
        - build_prompt
        - parse_lines
        - parse_line
        - prepare_image
        - plan_from_result
        - save_plan
        - provider_from_env
        - main

::: autonomous_ia.mcp_server
    options:
      members:
        - handle
        - serve
        - main

## Evidence and verification

::: autonomous_ia.evidence
    options:
      members:
        - Check
        - EvidenceRecord
        - Verdict
        - read_evidence
        - write_evidence
        - gate
        - gate_all

::: autonomous_ia.verifier
    options:
      members:
        - verify
        - ocr_text
        - ocr_problem
        - sha256

::: autonomous_ia.manifest
    options:
      members:
        - write_manifest
        - read_manifest
        - verify_manifest

## Report author and lint

::: autonomous_ia.author
    options:
      members:
        - write_report

::: autonomous_ia.report_lint
    options:
      members:
        - check
        - lint_file

::: autonomous_ia.vision
    options:
      members:
        - enabled
        - provider
        - review

## Backends and app adapters

::: autonomous_ia.backends.registry
    options:
      members:
        - select
        - usable

::: autonomous_ia.backends.pixel
    options:
      members:
        - PixelBackend

::: autonomous_ia.backends.atspi
    options:
      members:
        - AtspiBackend
        - available

::: autonomous_ia.backends.cdp
    options:
      members:
        - CdpBackend

::: autonomous_ia.apps.mysql
    options:
      members:
        - MySqlConnection
        - MySqlWorkbench

::: autonomous_ia.apps.packet_tracer
    options:
      members:
        - PacketTracer

::: autonomous_ia.apps.terminal
    options:
      members:
        - Terminal

## Configuration

::: autonomous_ia.config
    options:
      members:
        - Config
        - config_path

## Cheatsheet (machine-specific config)

::: autonomous_ia.cheatsheet
    options:
      members:
        - load_cheatsheet
        - get_app_config
        - cheatsheet_path

## App Fixers (auto-fix strategies)

::: autonomous_ia.app_fixers
    options:
      members:
        - AppFixer
        - FixStrategy
        - create_fixer

## Error Detection

::: autonomous_ia.error_detector
    options:
      members:
        - ErrorDetector
        - check_for_errors

## Process helpers

::: autonomous_ia.process
    options:
      members:
        - run
