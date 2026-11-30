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

## Configuration

::: autonomous_ia.config
    options:
      members:
        - Config
        - config_path

## Process helpers

::: autonomous_ia.process
    options:
      members:
        - run
