import subprocess
import sys
import textwrap

# Recorded traffic in a child process, so that a crash cannot stop pytest
SCRIPT = textwrap.dedent("""
    from tempfile import TemporaryDirectory
    import pybtls as pb

    vehicles = []
    for time in (10.0, 100.0):
        v = pb.Vehicle(no_axles=2)
        v.set_time(time)
        v.set_local_lane(1)
        v.set_axle_weights([5.0, 5.0])
        v.set_axle_spacings([4.0, 0.0])
        v.set_velocity(10.0)
        vehicles.append(v)

    traffic = pb.TrafficLoader(no_lane=1)
    traffic.add_traffic(traffic=vehicles)

    line = pb.InfluenceLine(IL_type="built-in")
    line.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=1)
    bridge.add_load_effect(inf_line_surf=line, threshold=0)

    out = pb.OutputConfig()
    out.set_event_output(write_time_history=True, write_each_event=True)
    out.set_fatigue_output(write_fatigue_event=True)

    with TemporaryDirectory() as d:
        sim = pb.Simulation(output_dir=d)
        sim.add_sim(
            traffic=traffic,
            bridge=bridge,
            output_config=out,
            time_step=0.125,
            min_gvw=35,
            tag="run",
        )
        sim.run(no_core=1)
    print("COMPLETED")
    """)

NOTICES = ("Flushing AllEvents buffer", "Flushing Fatigue buffer")


def test_empty_event_buffer_flush():
    # Vehicles below min_gvw: no event, so nothing to flush or report
    r = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        capture_output=True,
        text=True,
        timeout=300,
    )
    text = r.stdout + r.stderr
    assert r.returncode == 0, text
    assert "COMPLETED" in r.stdout, text
    assert not any(notice in text for notice in NOTICES), text
