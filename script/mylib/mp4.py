import datetime
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import humanize

from mylib import exif


def add_suffix_to_filename(file_path, suffix):
    path = Path(file_path)
    new_filename = f"{path.stem}{suffix}{path.suffix}"
    return str(path.with_name(new_filename))


def print_size(a_size, b_size):
    rate = (b_size / a_size - 1) * 100
    ratio = a_size / b_size if b_size else float('inf')
    s_diff = humanize.naturalsize(b_size - a_size)
    a_str = humanize.naturalsize(a_size)
    b_str = humanize.naturalsize(b_size)
    s = f"{rate:+.1f}%, {ratio:4.1f}x, {s_diff:>9}: {a_str:>9} -> {b_str:>9}"
    return s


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


def convert(inputs, crf=20, threshold=80, remove=False, no_metadata=False, dry=False, verbose=False, time=None):
    # Transfer
    report = []
    total_size_a = 0
    total_size_b = 0
    to_file = []
    for old_name in inputs:
        if not os.path.isfile(old_name):
            print(f'error: {old_name} does not exist!')
        assert (os.path.isfile(old_name))
        file_name, _ = os.path.splitext(old_name)
        new_name = f"{file_name}.enc"
        if time:
            new_name += f".{time}s"
        new_name += ".mp4"
        assert (old_name != new_name)

        cmd = []
        if not verbose:
            cmd += ['-loglevel', 'quiet', '-stats']
        if not no_metadata:
            cmd += ['-map', '0']
        cmd += ['-map', '0:v:0', '-map', '0:a:0?']
        cmd += ['-copy_unknown', '-map_metadata', '0']
        #meta.update({'preset': 'veryslow'})
        cmd += ['-c:a', 'copy']
        cmd += ['-c:v', 'libx265']
        cmd += ['-tag:v', 'hvc1']
        cmd += ['-crf', f'{crf}']
        # cmd += ['-r', f'60000/1001']
        if time != None:
            cmd += ['-t', time]

        cmd = ['ffmpeg', '-i', old_name] + cmd
        dirname = os.path.dirname(old_name)
        print(f"==== {old_name} -> {new_name} ==== at {dirname}")
        c = get_codec(old_name)
        total_seconds = get_duration(old_name)
        delta = datetime.timedelta(seconds=total_seconds)
        fsize = humanize.naturalsize(os.path.getsize(old_name))
        print(f"codec = {c}, time = {delta}, size = {fsize}")

        skip = False
        if os.path.isfile(new_name):
            d1 = get_duration(old_name)
            d2 = get_duration(new_name)
            error = abs(d1 - d2) / d1
            if error < 0.03:
                print(f"{new_name} exist with error={error:.2f}, skip")
                skip = True
            else:
                print("{} exist with error=abs({} - {})={}, override".format(new_name, d1, d2, error))

        if not skip:
            if not dry:
                tmp_name = tempfile.mktemp(suffix=".mp4")
                if os.path.isfile(tmp_name):
                    os.remove(tmp_name)
                cmd = cmd + [tmp_name]
                print(shlex.join(cmd))
                subprocess.run(cmd, check=True, stderr=sys.stderr)
                shutil.copyfile(tmp_name, new_name)
                os.remove(tmp_name)

        # Report
        size_a = os.path.getsize(old_name)
        size_b = os.path.getsize(new_name)
        single_s = print_size(size_a, size_b)
        print(single_s)
        total_size_a += size_a
        total_size_b += size_b
        total_s = print_size(total_size_a, total_size_b)
        print(f'{total_s} (total)')
        copy_model = exif.copy_model(old_name, new_name)
        print(copy_model)
        full_s = f"{single_s}: {old_name} -> {new_name}, {copy_model}"
        report.append(full_s)
        # Clean up
        if remove:
            to_file.append([False, full_s])
            sa = os.path.getsize(old_name)
            sb = os.path.getsize(new_name)
            do_remove = (1 - sb / sa) > (threshold / 100)
            if sa < (1024 * 1024 * 10):
                do_remove = False
            cmd = ['rm', '-fv', old_name]
            to_file.append([do_remove, shlex.join(cmd)])
            cmd = ['mv', old_name, add_suffix_to_filename(old_name, '.org')]
            to_file.append([not do_remove, shlex.join(cmd)])
            cmd = ['rm', '-fv', new_name]
            to_file.append([not do_remove, shlex.join(cmd)])
            to_file.append([True, ''])

    print("==== Final report ====")
    for r in report:
        print(r)
    total_s = print_size(total_size_a, total_size_b)
    print(f'{total_s} (total)')
    if remove:
        fname = 'remove_mp4.sh'
        with open(fname, 'w') as f:
            f.write('#/bin/bash\n')
            f.write('set -eux\n')
            f.write('\n')
            f.write('\n')
            for do_remove, l in to_file:
                if do_remove:
                    f.write(f'{l}\n')
                else:
                    f.write(f'# {l}\n')
        os.chmod(fname, 0o755)
        cmd = ['vi', fname]
        subprocess.run(cmd)
