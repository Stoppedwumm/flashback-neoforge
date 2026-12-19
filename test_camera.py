"""Run the generated travel guard against simulated local player and camera state."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parent / "build/port"
source = (root / "mixin/movement/MixinPlayerEntity.java").read_text()
guard = source.split("public void travel(Vec3 movementInput, CallbackInfo ci) {", 1)[1]
guard = guard.split("if ((Object)this instanceof LocalPlayer player", 1)[0]
guard = guard.replace("net.minecraft.client.Minecraft", "Minecraft").replace(
    "net.minecraft.core.Direction.Axis.Y", "0"
)
server = (root / "playback/ReplayServer.java").read_text()
place = server.split("public void placeNewPlayer(", 1)[1].split("super.placeNewPlayer(", 1)[0]
assert "serverPlayer instanceof ReplayPlayer viewer" in place
assert "setGameModeForPlayer(net.minecraft.world.level.GameType.SPECTATOR, null)" in place
assert "viewer.setDeltaMovement(net.minecraft.world.phys.Vec3.ZERO)" in place
assert "followLocalPlayerNextTick = !replayViewer.teleportTo(" in server

fixture = """
class CameraTest {
    static boolean replay = true, spectator = true;
    static class Flashback {
        static Object getReplayServer() { return replay ? client : null; }
    }
    static class Minecraft {
        static Minecraft getInstance() { return client; }
        LocalPlayer player = new LocalPlayer(), camera = player;
        Minecraft gameMode = this;
        boolean isSpectator() { return spectator; }
        LocalPlayer getCameraEntity() { return camera; }
    }
    static Minecraft client = new Minecraft();
    static class LocalPlayer {
        boolean flashback$ownsNoGravity, flying, mayfly, shift, passenger, noGravity;
        double y = -1;
        LocalPlayer input = this;
        LocalPlayer keyPresses = this;
        boolean shift() { return shift; }
        LocalPlayer getAbilities() { return this; }
        LocalPlayer getDeltaMovement() { return this; }
        double with(int axis, double value) { return value; }
        void setDeltaMovement(double value) { y = value; }
        boolean isPassenger() { return passenger; }
        boolean isNoGravity() { return noGravity; }
        void setNoGravity(boolean value) { noGravity = value; }
        void resetFallDistance() {}
        void travel() {
""" + guard + """
        }
    }
    public static void main(String[] args) {
        LocalPlayer p = client.player;
        p.travel();
        assert p.flying && p.mayfly && p.noGravity && p.y == 0;
        p.shift = true;
        p.flying = false;
        p.y = -0.5;
        p.travel();
        assert p.flying && p.y == -0.5;
        p.shift = false;
        p.y = 0.3;
        p.travel();
        assert p.y == 0.3;
        client.camera = new LocalPlayer();
        p.travel();
        assert !p.noGravity;
        client.camera.travel();
        assert !client.camera.flying;
        client.camera = p;
        p.flying = false;
        p.passenger = true;
        p.travel();
        assert !p.noGravity && !p.flying;
        p.passenger = false;
        spectator = false;
        p.travel();
        assert !p.noGravity && !p.flying;
        spectator = true;
        replay = false;
        p.travel();
        assert !p.noGravity && !p.flying;
        replay = true;
        p.noGravity = true;
        p.travel();
        replay = false;
        p.travel();
        assert p.noGravity;
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "CameraTest.java"
    path.write_text(fixture)
    subprocess.run(["javac", str(path)], check=True)
    subprocess.run(["java", "-ea", "-cp", tmp, "CameraTest"], check=True)
print("Camera state checks passed")
