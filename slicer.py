
#!/usr/bin/env python3

import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement

# --------------------------------------------------
# OpenDocument namespaces
# --------------------------------------------------

NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}

for prefix, uri in NS.items():
    ET.register_namespace(prefix, uri)


def tag_name(element):
    """Return XML tag without namespace."""
    return element.tag.split("}")[-1]


def children(element, name):
    """Return direct children matching a tag."""
    return [
        child for child in element
        if tag_name(child) == name
    ]


def attr(element, name):
    """Safely retrieve an XML attribute."""
    return element.get(name, "") if element is not None else ""


# --------------------------------------------------
# XML EXTRACTION
# --------------------------------------------------

def extract_xml(input_file):

    galaxies = []
    entries = []
    triggers = []
    topics = []
    parameters = []

    counters = {
        "galaxies": 0,
        "systems": 0,
        "entries": 0,
        "triggers": 0,
        "topics": 0,
        "parameters": 0
    }

    try:
        for event, element in ET.iterparse(
            input_file, events=("end",)
        ):

            name = tag_name(element)

            # --------------------------------------
            # GALAXIES
            # --------------------------------------

            if name == "galaxy":

                counters["galaxies"] += 1
                galaxy_id = f"G{counters['galaxies']:05d}"

                systems = children(element, "system")

                if not systems:
                    galaxies.append([
                        galaxy_id,
                        attr(element, "systemName"),
                        ""
                    ])

                for system in systems:
                    counters["systems"] += 1

                    galaxies.append([
                        galaxy_id,
                        attr(element, "systemName"),
                        attr(system, "type")
                    ])

                element.clear()

            # --------------------------------------
            # ENTRIES
            # --------------------------------------

            elif name == "entry":

                counters["entries"] += 1
                entry_id = f"E{counters['entries']:05d}"

                entries.append([
                    entry_id,
                    attr(element, "type")
                ])

                # ----------------------------------
                # TRIGGERS
                # ----------------------------------

                for trigger in children(element, "trigger"):

                    counters["triggers"] += 1
                    trigger_id = (
                        f"TR{counters['triggers']:05d}"
                    )

                    triggers.append([
                        trigger_id,
                        entry_id,
                        attr(trigger, "topicName")
                    ])

                # ----------------------------------
                # TOPICS
                # ----------------------------------

                for topics_container in children(
                    element, "topics"
                ):

                    for topic in children(
                        topics_container, "topic"
                    ):

                        counters["topics"] += 1
                        topic_id = (
                            f"T{counters['topics']:05d}"
                        )

                        topics.append([
                            topic_id,
                            entry_id,
                            attr(topic, "topicName"),
                            attr(topic, "infoPath"),
                            attr(topic, "profile")
                        ])

                        # --------------------------
                        # PARAMETERS
                        # --------------------------

                        for params_container in children(
                            topic, "params"
                        ):

                            for param in children(
                                params_container, "param"
                            ):

                                counters["parameters"] += 1
                                param_id = (
                                    f"P{counters['parameters']:06d}"
                                )

                                parameters.append([
                                    param_id,
                                    topic_id,
                                    entry_id,
                                    attr(param, "description"),
                                    attr(param, "field"),
                                    attr(param, "type")
                                ])

                element.clear()

    except ET.ParseError as error:
        raise RuntimeError(
            f"Invalid XML: {error}"
        ) from error

    return {
        "Galaxies": (
            ["Galaxy ID", "System Name", "System Type"],
            galaxies
        ),
        "Entries": (
            ["Entry ID", "Entry Type"],
            entries
        ),
        "Triggers": (
            ["Trigger ID", "Entry ID", "Topic Name"],
            triggers
        ),
        "Topics": (
            ["Topic ID", "Entry ID", "Topic Name",
             "Info Path", "Profile"],
            topics
        ),
        "Parameters": (
            ["Parameter ID", "Topic ID", "Entry ID",
             "Description", "Field", "Type"],
            parameters
        ),
        "Summary": (
            ["Metric", "Count"],
            [[key, value] for key, value in counters.items()]
        )
    }


# --------------------------------------------------
# OPEN DOCUMENT SPREADSHEET GENERATOR
# --------------------------------------------------

def create_ods(output_file, worksheets):

    root = Element(
        f"{{{NS['office']}}}document-content",
        {f"{{{NS['office']}}}version": "1.3"}
    )

    spreadsheet = SubElement(
        SubElement(root, f"{{{NS['office']}}}body"),
        f"{{{NS['office']}}}spreadsheet"
    )

    for sheet_name, (headers, rows) in worksheets.items():

        table = SubElement(
            spreadsheet,
            f"{{{NS['table']}}}table",
            {f"{{{NS['table']}}}name": sheet_name}
        )

        all_rows = [headers] + rows

        for row_data in all_rows:

            row = SubElement(
                table,
                f"{{{NS['table']}}}table-row"
            )

            for value in row_data:

                cell = SubElement(
                    row,
                    f"{{{NS['table']}}}table-cell",
                    {f"{{{NS['office']}}}value-type": "string"}
                )

                paragraph = SubElement(
                    cell,
                    f"{{{NS['text']}}}p"
                )

                paragraph.text = str(value)

    content_xml = ET.tostring(
        root,
        encoding="utf-8",
        xml_declaration=True
    )

    manifest = b'''<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest
 xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"
 manifest:version="1.3">
 <manifest:file-entry
  manifest:full-path="/"
  manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>
 <manifest:file-entry
  manifest:full-path="content.xml"
  manifest:media-type="text/xml"/>
</manifest:manifest>'''

    # The mimetype entry must be first and uncompressed.
    with zipfile.ZipFile(output_file, "w") as ods:

        ods.writestr(
            "mimetype",
            "application/vnd.oasis.opendocument.spreadsheet",
            compress_type=zipfile.ZIP_STORED
        )

        ods.writestr(
            "content.xml",
            content_xml,
            compress_type=zipfile.ZIP_DEFLATED
        )

        ods.writestr(
            "META-INF/manifest.xml",
            manifest,
            compress_type=zipfile.ZIP_DEFLATED
        )


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    if len(sys.argv) < 2:
        print("Usage: python3 extract_xml.py input.xml [output.ods]")
        sys.exit(1)

    input_file = Path(sys.argv[1])

    output_file = (
        Path(sys.argv[2])
        if len(sys.argv) > 2
        else Path("extracted_data.ods")
    )

    if not input_file.is_file():
        print(f"ERROR: Input file not found: {input_file}")
        sys.exit(1)

    print("Starting XML extraction...")

    try:
        worksheets = extract_xml(input_file)

        print("Generating OpenDocument spreadsheet...")

        create_ods(output_file, worksheets)

        print("\nExtraction completed successfully!")
        print(f"Output: {output_file.resolve()}")

        print("\nRecords extracted:")

        for name, (headers, rows) in worksheets.items():
            if name != "Summary":
                print(f"{name}: {len(rows)}")

    except (OSError, RuntimeError, zipfile.BadZipFile) as error:
        print(f"ERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
