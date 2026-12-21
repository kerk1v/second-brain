# 0045 — Text alignment (left, center, right) in the WYSIWYG editor

- Status: Accepted; implementation in progress
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

The TipTap editor (ADR [0031](0031-editor-tiptap-images-v2.md)) had no way to
align text. The owner asked for left, center and right alignment in the
WYSIWYG editor and for the change to be documented.

TipTap provides `@tiptap/extension-text-align`, which adds a `textAlign`
attribute to configured block node types, renders it as an inline
`text-align` style, parses it back from pasted HTML and provides
`setTextAlign`, `unsetTextAlign` and `toggleTextAlign` commands plus
`Mod-Shift-l/e/r` shortcuts.

## Decisions

- Use `@tiptap/extension-text-align` (same TipTap version as the rest of the
  editor) configured with:
  - types: `paragraph`, `heading` (levels 1–4) and `blockquote`;
  - alignments: `left`, `center`, `right` (justification is not offered);
  - default alignment null, meaning left/inherited so existing notes keep
    their current appearance and the document JSON stays clean.
- Add a text-alignment group to the editor toolbar with icon buttons for
  **Align left**, **Align center** and **Align right** (`AlignLeft`,
  `AlignCenter`, `AlignRight` from lucide-react), `aria-pressed` reflecting
  the current block's alignment, and localized labels/titles. Buttons appear
  only in the editable toolbar (read-only viewers see no toolbar). Keyboard
  shortcuts `Ctrl/Cmd+Shift+L/E/R` come from the extension.
- The alignment attribute is stored on the ProseMirror block node
  (`attrs.textAlign`) in the existing v2 document JSON; no schema version
  bump or backend data migration is needed. The realtime server schema
  mirrors the same `TextAlign` extension so collaborative Yjs state
  round-trips alignment and snapshots keep it.
- Alignment does not affect plaintext extraction, search, link extraction or
  attachment handling; it is presentation only.
- Toolbar labels are added to all ten locale catalogues.

## Consequences

- Users can align paragraphs, headings and blockquotes left, center or right
  from the toolbar or keyboard; alignment survives saving, version history,
  HTML copy/paste and live collaboration.
- Existing content without `textAlign` renders unchanged as left-aligned.
- Justified text and alignment of list items, code blocks, tables or images
  are not included; they remain possible later if requested.

## Verification

- Web tests: editor extension HTML round-trip (render `text-align` styles and
  parse them back on paragraphs, headings and blockquotes); toolbar buttons
  set/switch alignment and reflect `aria-pressed`; read-only mode hides the
  alignment controls; i18n key parity for all locales.
- Realtime tests: Yjs round-trip preserves `textAlign` on paragraph/heading.
- Full checks: web `tsc --noEmit`, `eslint`, `vitest`, `pnpm build`;
  realtime `typecheck` and tests; live verification on `secondbrain-test`.
