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
