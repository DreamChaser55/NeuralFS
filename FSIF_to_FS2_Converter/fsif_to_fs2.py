# fsif_to_fs2.py
# Main executable script for the converter.

import argparse
import sys
import logging
import tempfile
import yaml
from pathlib import Path

if not __package__:  # Direct invocation from a source checkout.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from FSIF_to_FS2_Converter.Advanced_SEXP_Validator import advanced_sexp_validator
from FSIF_to_FS2_Converter.mission_loader import load_mission_with_yaml_root
from FSIF_to_FS2_Converter.fs2_writer import FS2Writer
from FSIF_to_FS2_Converter.tts_provider_base import TTS_PROVIDERS as _REAL_TTS_PROVIDERS
from FSIF_to_FS2_Converter.validator import Validator
from FSIF_to_FS2_Converter.validator.diagnostics import Diagnostic, report, write_report
from FSIF_to_FS2_Converter.voice_manager import VoiceManager
from common.utils import conversion_output, sanitize_path

# Setup basic module logger
logger = logging.getLogger(__name__)


# Valid explicit TTS provider names accepted by the CLI and the tts_settings dict.
# The special sentinel value None means "defer to the FSIF file setting".
_KNOWN_PROVIDERS = _REAL_TTS_PROVIDERS | {'none'}


def _compute_intended_provider(cli_provider, fsif_provider) -> str:
    """Return the intended TTS provider following CLI/caller > FSIF > none precedence.

    Normalises inputs to lowercase, then applies the precedence chain:
      1. ``cli_provider`` if it is a recognised provider name.
      2. ``fsif_provider`` if it is a recognised provider name.
      3. ``'none'`` when neither source specifies a provider.

    Unlike ``resolve_tts_provider()``, this helper is not aware of whether TTS
    generation is enabled — it simply returns the declared/intended provider,
    which may legitimately be ``'none'``.

    Returns one of ``_KNOWN_PROVIDERS``.
    """
    if cli_provider is not None:
        cli_provider = str(cli_provider).lower().strip()
    if fsif_provider is not None:
        fsif_provider = str(fsif_provider).lower().strip()

    if cli_provider in _KNOWN_PROVIDERS:
        return cli_provider
    if fsif_provider in _KNOWN_PROVIDERS:
        return fsif_provider
    return 'none'


def _should_warn_tts_requested_without_provider(tts_enabled: bool, final_provider: str) -> bool:
    """Return True when TTS was requested but no real provider will run."""
    return bool(tts_enabled) and final_provider == 'none'


def resolve_tts_provider(
    tts_enabled: bool,
    cli_provider,   # str | None
    fsif_provider,  # str | None
):
    """Resolve the effective TTS provider name and generation-enabled flag.

    Provider precedence (CLI/caller > FSIF file > no-provider sentinel 'none'):
    1. ``tts_enabled=False`` always yields ``final_provider='none'`` and
       ``generation_enabled=False``, but ``validation_provider`` still reflects
       any explicitly selected real provider so voice-name validation can use the
       correct voice list. If no real provider is selected, ``validation_provider``
       is ``None`` and provider-specific voice-name validation is skipped.
    2. ``cli_provider`` (one of ``_KNOWN_PROVIDERS``) overrides the FSIF setting.
    3. ``fsif_provider`` (``audio.tts_provider``) is used when ``cli_provider``
       is ``None``.
    4. Falls back to ``'none'`` when neither source specifies a provider.

    Returns ``(final_provider, generation_enabled, validation_provider)`` where
    ``validation_provider`` is one of the real providers or ``None``.
    Pass ``cli_provider=None`` to defer to the FSIF file setting.
    """
    intended = _compute_intended_provider(cli_provider, fsif_provider)
    validation_provider = intended if intended in _REAL_TTS_PROVIDERS else None

    if not tts_enabled:
        return ('none', False, validation_provider)

    final_provider = intended
    generation_enabled = (final_provider in _REAL_TTS_PROVIDERS)
    return (final_provider, generation_enabled, validation_provider)

def process_mission(input_file, output_file=None, tts_settings=None, validate_only=False, diagnostics_json=None,
                    report_html=None, report_trace=None):
    """
    Core conversion logic.
    
    :param input_file: Path to the .fsif file.
    :param output_file: Optional path for the output .fs2 file.
    :param tts_settings: Dictionary containing TTS options:
                         - enabled: bool (default False)
                         - provider: str | None (default: None, i.e. defer to FSIF file setting)
                         - mode: str (default 'unique', can be 'unique', 'overwrite', or 'keep')
                         - dry_run: bool (default False)
                         - api_keys / model_ids: overrides keyed by provider name
                         - api_key / model_id: optional defaults for single-provider callers
    :param validate_only: When True, run all validation (FSIF loading, standard validator,
                          advanced SEXP validator, voice-name checks) and return without writing
                          an FS2 file or running TTS filename normalization / voice generation.
                          Exit status semantics are preserved: True on clean validation, False on
                          any validation failure. Defaults to False (normal conversion behavior).
    :return: True if successful, False otherwise.
    """
    # Default TTS settings
    tts_opts = {
        'enabled': False,
        'provider': None,
        'mode': 'unique', # unique | overwrite | keep
        'dry_run': False,
        'api_key': None,
        'model_id': None,
        'rate_limit_delay': 0.0
    }
    
    if tts_settings:
        tts_opts.update(tts_settings)

    ip = Path(sanitize_path(input_file))
    if not ip.exists() or not ip.is_file():
        logger.error(f"[ERROR] Input file not found at '{ip}'")
        return False

    if ip.suffix.lower() != '.fsif':
        logger.error("[ERROR] Input file must have a .fsif extension.")
        return False

    if validate_only:
        requested = sanitize_path(output_file)
        op = Path(requested) if requested else ip.with_suffix('.fs2')
    else:
        try:
            op = conversion_output(ip, output_file, '.fs2')
            if op.exists() and not op.is_file():
                raise ValueError(f"Output '{op}' is not a file.")
        except (ValueError, OSError) as exc:
            logger.error("[ERROR] %s", exc)
            return False

    logger.info(f"[INFO] Loading and processing '{ip}'...")
    try:
        # Load mission (without voice generation)
        mission, fsif_root_node = load_mission_with_yaml_root(str(ip))
    except ValueError as e:
        # Covers FSIF schema errors, YAML parse errors re-raised by the loader,
        # version mismatches, and all other load-time validation failures.
        logger.error(f"[ERROR] Validation failed during loading: {e}")
        if diagnostics_json:
            write_report(diagnostics_json, report([Diagnostic("FSIF_SCHEMA", "error", "mission", (), str(e))]))
        return False
    except yaml.YAMLError as e:
        # Defensive: yaml.YAMLError should normally be caught and re-raised
        # as ValueError inside mission_loader, but catch it here too so that
        # any future code path that omits that conversion still fails cleanly.
        logger.error(f"[ERROR] YAML parse error in '{ip}': {e}")
        return False
    except OSError as e:
        logger.error(f"[ERROR] Could not read FSIF file '{ip}': {e}")
        return False
    except Exception as e:
        # Pydantic ValidationError or any other unexpected exception during
        # loading — log with a stack trace so bugs remain visible, then abort.
        logger.exception(f"[ERROR] Unexpected error while loading '{ip}': {e}")
        return False

    # Determine final TTS provider and enable state via the canonical helper.
    # resolve_tts_provider() encodes the full precedence in one tested place:
    #   CLI/caller > FSIF file > no-provider sentinel ('none').
    fsif_tts_provider = mission.audio.tts_provider if mission.audio and mission.audio.tts_provider else None
    tts_requested = bool(tts_opts.get('enabled'))
    final_provider, generation_enabled, validation_provider = resolve_tts_provider(
        tts_enabled=tts_requested and not validate_only,
        cli_provider=tts_opts.get('provider'),
        fsif_provider=fsif_tts_provider,
    )

    if not validate_only:
        if generation_enabled:
            logger.info(f"[INFO] TTS Generation enabled. TTS provider: {final_provider}")
        elif _should_warn_tts_requested_without_provider(tts_requested, final_provider):
            logger.warning(
                "[WARNING] TTS generation requested, but no active TTS provider was specified "
                "(or the provider was explicitly set to 'none'); skipping TTS generation."
            )
        elif validation_provider:
            logger.info(f"[INFO] TTS generation disabled (provider specified for voice-name validation: {validation_provider}).")
        else:
            logger.info("[INFO] TTS generation disabled (no TTS provider specified; voice-name validation skipped).")

    # Extended Validation
    logger.info(f"[INFO] Validating mission structure...")
    # Determine root directory (where script/Documentation are)
    # We assume fsif_to_fs2.py is in the FSIF_to_FS2_Converter subdirectory, so root is parent.
    root_dir = Path(__file__).parent.parent.resolve()
    validator = Validator(mission, root_dir, ip, tts_provider=validation_provider,
                          fsif_root_node=fsif_root_node, fs2_path=op)
    is_valid = validator.validate(check_player_outcomes=False)

    # Advanced SEXP Validation (Core Feature)
    logger.info("[INFO] Running Advanced SEXP Validation...")
    try:
        if not advanced_sexp_validator.validate_mission(
            mission, sexp_cache=validator.sexp_cache, warnings=validator.warnings, diagnostics=validator,
        ):
            is_valid = False
    except Exception as e:
        logger.exception(f"[ERROR] Advanced SEXP validation crashed: {e}")
        is_valid = False

    if diagnostics_json:
        write_report(diagnostics_json, validator.diagnostic_report())
    if not is_valid:
        logger.error("[ERROR] Validation failed. See logs above for details.")
        return False

    if report_html:
        from FSIF_to_FS2_Converter.mission_report import write_html
        try:
            write_html(validator, ip, report_html, report_trace)
        except (OSError, ValueError, KeyError) as exc:
            logger.error("[ERROR] Cannot create mission report. %s", exc)
            return False

    # Validation-only / log-only mode: return here without writing FS2 or running TTS.
    if validate_only:
        suffix = " (with warnings)" if validator.warnings else ""
        logger.info(f"[SUCCESS] Validation successful{suffix}; no FS2 file written (validation-only mode).")
        return True

    try:
        op.parent.mkdir(parents=True, exist_ok=True)
        if generation_enabled:
            # Test actual access before normalizing or paying to synthesize voice files.
            with tempfile.TemporaryFile(dir=op.parent):
                pass
    except OSError as exc:
        logger.error("[ERROR] Cannot write to output directory '%s': %s", op.parent, exc)
        return False

    mode = str(tts_opts['mode']).lower().strip()
    if mode not in {'unique', 'overwrite', 'keep'}:
        logger.warning(f"[WARNING] Unknown TTS mode '{mode}', defaulting to 'unique'.")
        mode = 'unique'
    tts_opts['mode'] = mode

    # Voice Filename Normalization (if TTS enabled)
    if generation_enabled:
        logger.info(f"[INFO] Normalizing voice filenames (Mode: {mode})...")
        # Update tts_opts so VoiceManager uses the resolved provider
        tts_opts['provider'] = final_provider
        vm = VoiceManager(mission, ip, tts_opts)
        vm.process()
    else:
        logger.info("[INFO] TTS disabled: Skipping voice filename generation (voice lines will be silent in FS2).")

    # Generate TTS voice files (if enabled and library available)
    if generation_enabled:
        try:
            from FSIF_to_FS2_Converter.tts_provider_base import TTSConfig, get_provider
            
            tts_config = TTSConfig(
                provider=final_provider,
                skip_existing=(mode != 'overwrite'),
                dry_run=tts_opts['dry_run'],
                api_key=(tts_opts.get('api_keys') or {}).get(final_provider) or tts_opts.get('api_key'),
                model_id=(tts_opts.get('model_ids') or {}).get(final_provider) or tts_opts.get('model_id'),
                rate_limit_delay=tts_opts.get('rate_limit_delay', 0.0)
            )
            
            generator = get_provider(tts_config)
            if not tts_config.dry_run and not generator.is_available():
                logger.error("[ERROR] TTS provider '%s' is unavailable. Install the %s-tts extra.", final_provider, final_provider)
                return False
            logger.info(f"[INFO] Generating voice files (Provider: {final_provider}, Mode: {mode})...")
            items = generator.collect_items_from_mission(mission, ip.parent)
            generated = generator.generate_all(items)
            if tts_config.dry_run:
                logger.info("[INFO] [DRY RUN] Would generate %d voice file(s)", generated)
            else:
                logger.info("[INFO] Generated %d voice file(s), skipped %d", generated, len(items) - generated)
        except Exception as e:
            logger.exception(f"[ERROR] TTS generation failed: {e}")
            return False

    logger.info(f"[INFO] Writing to '{op}'...")
    
    # Allow logic errors to propagate with stack trace
    try:
        writer = FS2Writer(mission, str(op))
        writer.write_mission()
        suffix = " (with warnings)" if validator.warnings else ""
        logger.info(f"[SUCCESS] Conversion successful{suffix}.")
        return True
    except OSError as e:
        logger.error(f"[ERROR] IO failure while writing FS2 file: {e}")
        return False


def main():
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    parser = argparse.ArgumentParser(
        description="Convert a .fsif (FreeSpace Intermediate Format) file to a .fs2 mission file.")
    parser.add_argument("input_file", help="Path to the input .fsif file.")
    parser.add_argument("-o", "--output", help="Path to write the output .fs2 file")
    
    # TTS options
    parser.add_argument("--enable-tts", dest="tts", action="store_true", default=False,
                        help="Enable automatic TTS generation (default: disabled)")
    
    # Mode selection
    parser.add_argument("--tts-mode", dest="tts_mode", choices=['unique', 'overwrite', 'keep'],
                        help="Voice filename strategy: 'unique' (default, rename new files), 'overwrite' (replace existing), 'keep' (reuse name, skip TTS)")

    # Legacy flags mapped to mode
    parser.add_argument("--tts-skip-existing", dest="tts_skip_legacy", action="store_true",
                        help="[Deprecated] Alias for --tts-mode keep")
    parser.add_argument("--tts-overwrite", dest="tts_overwrite_legacy", action="store_true",
                        help="[Deprecated] Alias for --tts-mode overwrite")
    
    # Provider selection
    parser.add_argument("--tts-provider", dest="tts_provider", choices=sorted(_KNOWN_PROVIDERS),
                        default=None, help="TTS Provider to use (overrides FSIF setting)")

    parser.add_argument("--tts-dry-run", dest="tts_dry_run", action="store_true",
                        help="Show what TTS would generate without calling API")
    
    # API Keys
    parser.add_argument("--google-api-key", dest="google_api_key",
                        help="Google API Key for TTS generation")
    parser.add_argument("--elevenlabs-api-key", dest="elevenlabs_api_key",
                        help="ElevenLabs API Key for TTS generation")
    parser.add_argument("--inworld-api-key", dest="inworld_api_key",
                        help="Inworld API Key for TTS generation")
    
    parser.add_argument("--google-model", dest="google_model",
                        help="Google TTS model ID (default: gemini-3.1-flash-tts-preview)")
    parser.add_argument("--elevenlabs-model", dest="elevenlabs_model",
                        help="ElevenLabs model ID (default: eleven_v3)")
    parser.add_argument("--inworld-model", dest="inworld_model",
                        help="Inworld model ID (default: inworld-tts-1.5-max)")
    
    parser.add_argument("--tts-rate-limit-delay", dest="tts_rate_limit_delay", type=float, default=0.0,
                        help="Delay in seconds between consecutive TTS API calls (default: 0.0)")

    # Validation-only / log-only mode
    parser.add_argument("--validate-only", dest="validate_only", action="store_true", default=False,
                        help="Run all validation checks and exit without writing an FS2 file or generating TTS output.")

    parser.add_argument("--report-html", type=Path, help="Write an offline mission report")
    parser.add_argument("--report-trace", type=Path, help="Overlay a completed matching playtest directory")
    parser.add_argument("--diagnostics-json", type=Path, help="Write structured validation results to JSON")
    args = parser.parse_args()
    if args.report_trace and not args.report_html:
        parser.error("--report-trace requires --report-html")
    if args.diagnostics_json and args.diagnostics_json.suffix.lower() != ".json":
        parser.error("--diagnostics-json requires a .json file")

    # Determine mode priority: explicit mode > overwrite flag > skip flag > default
    mode = args.tts_mode
    if mode is None:
        if args.tts_overwrite_legacy:
            mode = 'overwrite'
        elif args.tts_skip_legacy:
            mode = 'keep'
        else:
            mode = 'unique'

    # Map args to tts_settings dict
    tts_settings = {
        'enabled': args.tts,
        'provider': args.tts_provider,
        'mode': mode,
        'dry_run': args.tts_dry_run,
        'api_keys': {'google': args.google_api_key, 'elevenlabs': args.elevenlabs_api_key, 'inworld': args.inworld_api_key},
        'model_ids': {'google': args.google_model, 'elevenlabs': args.elevenlabs_model, 'inworld': args.inworld_model},
        'rate_limit_delay': args.tts_rate_limit_delay
    }

    logger.info(f"Input file: {args.input_file}")
    success = process_mission(args.input_file, args.output, tts_settings, validate_only=args.validate_only,
                              diagnostics_json=args.diagnostics_json, report_html=args.report_html,
                              report_trace=args.report_trace)
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
