"""Item, carton and location labels (IMPLEMENTATION_PLAN step 22, LABEL_PRINTING_DELTA).

One layout in millimetres, three renderers (P-305): :mod:`.svg` for the console's preview,
:mod:`.pdf` for downloads, :mod:`.zpl` for the Zebras. Text is fitted once, in
:mod:`.layout` (P-308), so every renderer draws the same lines. Templates and stocks are the
versioned files ``templates.json`` and ``stocks.json`` beside this module (:mod:`.config`).
Nothing here touches the database or a printer: :mod:`services.label_service` does.
"""
