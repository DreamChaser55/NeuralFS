"""Export the table's fighter and bomber weapon bank counts as a reference."""

from pathlib import Path

if __package__:
    from .parse_tables import FIGHTER_BOMBER_FLAGS, read_ship_specs
else:
    from parse_tables import FIGHTER_BOMBER_FLAGS, read_ship_specs


def extract_hardpoints():
    root_dir = Path(__file__).resolve().parents[2]
    input_file = root_dir / "FSIF_to_FS2_Converter" / "ship_tables.txt"
    output_file = root_dir / "Documentation" / "FSO and fs2 format" / "fighter_bomber_hardpoints.md"
    if not input_file.exists():
        print(f"Error: {input_file} not found.")
        return

    ships = read_ship_specs(input_file)
    hardpoints = {name: spec["hardpoints"] for name, spec in ships.items()
                  if FIGHTER_BOMBER_FLAGS & spec["flags"]}
    with output_file.open("w", encoding="utf-8") as output:
        output.write("# Fighter and Bomber Hardpoint Configuration\n")
        for ship, banks in sorted(hardpoints.items()):
            output.write(f"\n## {ship}\n")
            output.write(f"- Primary: {banks['primary']}\n")
            output.write(f"- Secondary: {banks['secondary']}\n")
    print(f"Extracted {len(hardpoints)} fighters/bombers. Saved to {output_file}.")


if __name__ == "__main__":
    extract_hardpoints()
