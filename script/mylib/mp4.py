import datetime
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import humanize
import yaml

from mylib import devices, exif


def add_suffix_to_filename(path, suffix):
    return path.with_name(f"{path.stem}{suffix}{path.suffix}")


def print_size(a_size, b_size):
    if not a_size:
        return 'no size'
    rate = (b_size / a_size - 1) * 100
    ratio = a_size / b_size if b_size else float('inf')
    s_diff = humanize.naturalsize(b_size - a_size)
    a_str = humanize.naturalsize(a_size)
    b_str = humanize.naturalsize(b_size)
    return f"{rate:+.1f}%, {ratio:4.1f}x, {s_diff:>9}: {a_str:>9} -> {b_str:>9}"


def get_duration(file):
    cmd = ['ffprobe', '-i', file, '-show_entries', 'format=duration', '-v', 'quiet', '-of', 'csv=p=0']
    output = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()
    return float(output)


def get_codec(file):
    cmd = [
        'ffprobe', '-i', file, '-select_streams', 'v:0', '-show_entries', 'stream=codec_name', '-v', 'quiet', '-of',
        'csv=p=0'
    ]
    output = subprocess.run(
        cmd,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout.decode('utf-8').strip()
    return output


def find_timezone(path):
    """Hours from UTC in the nearest timezone.txt (YAML) with a timezone, from the folder of path upwards, or None."""
    for folder in path.absolute().parents:
        config = folder / 'timezone.txt'
        if not config.is_file():
            continue
        try:
            info = yaml.safe_load(config.read_text(encoding='utf-8')) or {}
        except yaml.YAMLError as e:
            raise ValueError(f'{config}: {e}')
        if not isinstance(info, dict):
            raise ValueError(f'{config}: should be like "timezone: -8", with a space after the colon')
        if 'timezone' not in info:
            continue
        hours = info['timezone']
        if type(hours) not in (int, float) or not -12 <= hours <= 14:  # YAML reads -08:00 as -480
            raise ValueError(f'{config}: timezone should be the hours from UTC, e.g. -8')
        return hours
    return None


def convert(inputs, crf=20, threshold=80, remove=False, no_metadata=False, dry=False, verbose=False, time=None):
    report = []
    errors = []
    total_size_a = 0
    total_size_b = 0
    to_file = []
    for old_path in map(Path, inputs):
        try:
            if not old_path.is_file():
                raise FileNotFoundError('does not exist')
            timezone = find_timezone(old_path)
            new_suffix = f".enc.{time}s.mp4" if time else ".enc.mp4"
            new_path = old_path.with_suffix(new_suffix)
            assert old_path != new_path

            cmd = []
            if not verbose:
                cmd += ['-loglevel', 'quiet', '-stats']
            if no_metadata:
                cmd += ['-map', '0:v:0', '-map', '0:a:0?']
            else:
                cmd += ['-map', '0']
            cmd += ['-copy_unknown', '-map_metadata', '0']
            cmd += ['-c:a', 'copy']
            cmd += ['-c:v', 'libx265']
            cmd += ['-tag:v', 'hvc1']
            cmd += ['-crf', f'{crf}']
            if time is not None:
                cmd += ['-t', time]

            cmd = ['ffmpeg', '-i', str(old_path)] + cmd
            print(f"==== {old_path} -> {new_path} ==== at {old_path.parent}")
            c = get_codec(old_path)
            total_seconds = get_duration(old_path)
            delta = datetime.timedelta(seconds=total_seconds)
            fsize = humanize.naturalsize(old_path.stat().st_size)
            print(f"codec = {c}, time = {delta}, size = {fsize}")

            skip = False
            if new_path.is_file():
                d1 = get_duration(old_path)
                d2 = get_duration(new_path)
                error = abs(d1 - d2) / d1
                if error < 0.03:
                    print(f"{new_path} exist with error={error:.2f}, skip")
                    skip = True
                else:
                    print(f"{new_path} exist with error=abs({d1} - {d2})={error}, override")

            if not skip:
                if not dry:
                    tmp_path = Path(tempfile.mktemp(suffix=".mp4"))
                    if tmp_path.is_file():
                        tmp_path.unlink()
                    cmd = cmd + [str(tmp_path)]
                    print(shlex.join(cmd))
                    try:
                        subprocess.run(cmd, check=True, stderr=sys.stderr)
                        shutil.copyfile(tmp_path, new_path)
                    finally:
                        tmp_path.unlink(missing_ok=True)

            # Report
            size_a = old_path.stat().st_size
            size_b = new_path.stat().st_size
            single_s = print_size(size_a, size_b)
            print(single_s)
            total_size_a += size_a
            total_size_b += size_b
            total_s = print_size(total_size_a, total_size_b)
            print(f'{total_s} (total)')
            src_info = devices.read_info(old_path, timezone)
            dst_info = devices.read_info(new_path)
            if src_info == dst_info:
                status = 'no change'
            elif dry:
                status = 'dry run'
            else:
                status = exif.copy_info(str(old_path), str(new_path), src_info)
                dst_info = devices.read_info(new_path)
            print(f'src: {src_info}')
            print(f'dst: {dst_info} ({status})')
            full_s = f"{single_s}: {old_path} -> {new_path}, {dst_info} ({status})"
            report.append(full_s)
            # Clean up
            if remove:
                to_file.append([False, full_s])
                do_remove = (1 - size_b / size_a) > (threshold / 100)
                if size_a < (1024 * 1024 * 10):
                    do_remove = False
                cmd = ['rm', '-fv', str(old_path)]
                to_file.append([do_remove, shlex.join(cmd)])
                cmd = ['mv', str(old_path), str(add_suffix_to_filename(old_path, '.org'))]
                to_file.append([not do_remove, shlex.join(cmd)])
                cmd = ['rm', '-fv', str(new_path)]
                to_file.append([not do_remove, shlex.join(cmd)])
                to_file.append([True, ''])
        except Exception as e:  # e.g. ffmpeg fails, go on with the next video
            error_s = f'error: {old_path}: {e}'
            print(error_s)
            report.append(error_s)
            errors.append(error_s)

    print("==== Final report ====")
    for r in report:
        print(r)
    total_s = print_size(total_size_a, total_size_b)
    print(f'{total_s} (total)')
    if errors:
        print(f'==== {len(errors)} failed ====')
        for e in errors:
            print(e)
    if remove:
        script_path = Path('remove_mp4.sh')
        with script_path.open('w') as f:
            f.write('#/bin/bash\n')
            f.write('set -eux\n')
            f.write('\n')
            f.write('\n')
            for do_remove, l in to_file:
                if do_remove:
                    f.write(f'{l}\n')
                else:
                    f.write(f'# {l}\n')
        script_path.chmod(0o755)
        cmd = ['vi', script_path]
        subprocess.run(cmd)
