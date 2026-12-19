from pathlib import Path
import re, json

root = next(Path(".").glob("Flashback-*/src/main"))
src = root / "java/com/moulberry/flashback"
for file in src.rglob("*.java"):
    f = file.relative_to(src).as_posix()
    if f.startswith(
        (
            "compat/Bobby",
            "mixin/compat/fabric/",
            "mixin/compat/bobby/",
            "FlashbackModMenuApiImpl",
            "mixin/language/MixinClientLanguage",
        )
    ):
        continue
    t = file.read_text()
    # Optional mods are only touched through guarded calls or pseudo mixins.
    if f.endswith("SimpleVoiceChatPlugin.java"):
        t = t.replace(
            "public class SimpleVoiceChatPlugin",
            "@de.maxhenkel.voicechat.api.ForgeVoicechatPlugin\npublic class SimpleVoiceChatPlugin",
        )
    if f.endswith("DistantHorizonsSupport.java"):
        t = t.replace(
            "if (entry.getValue().exists())",
            "if (entry.getValue() != null && entry.getValue().exists())",
        )
        t = t.replace(
            "paths.put(level.getDimensionName(), level.getDhSaveFolder());",
            "File folder = level.getDhSaveFolder(); if (folder != null) paths.put(level.getDimensionName(), folder);",
        )
    if f.startswith("mixin/compat/"):
        t = re.sub(
            r"^(@IfModLoaded.*|import com.moulberry.mixinconstraints.*|import com.replaymod.*|import net.irisshaders.*)\n",
            "",
            t,
            flags=re.M,
        )
        t = t.replace(
            "value = ReplayModRecording.class",
            'targets = "com.replaymod.recording.ReplayModRecording"',
        )
        t = t.replace(
            "value = SystemTimeUniforms.Timer.class",
            'targets = "net.irisshaders.iris.uniforms.SystemTimeUniforms$Timer"',
        )
        t = t.replace(
            'method = "renderBlockEntities"',
            'method = {"extractBlockEntities", "renderBlockEntities"}',
        )

    if f == "Flashback.java":
        t = t.replace(
            "public class Flashback implements ModInitializer, ClientModInitializer {",
            """import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.client.event.*;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import net.neoforged.bus.api.IEventBus;

@net.neoforged.fml.common.Mod(value="flashback", dist=net.neoforged.api.distmarker.Dist.CLIENT)
public class Flashback {
    public Flashback(IEventBus bus) {
        bus.addListener(this::payloads);
        bus.addListener(this::handlers);
        bus.addListener(this::debugEntries);
        bus.addListener((RegisterKeyMappingsEvent event) -> {
            event.registerCategory(category);
            event.register(createMarker1KeyBind);
            event.register(createMarker2KeyBind);
            event.register(createMarker3KeyBind);
            event.register(createMarker4KeyBind);
        });
        onInitializeClient();
    }
    public static void send(net.minecraft.server.level.ServerPlayer player, net.minecraft.network.protocol.common.custom.CustomPacketPayload payload) {
        if (!(player instanceof com.moulberry.flashback.playback.FlashbackFakePlayer))
            player.connection.send(new net.minecraft.network.protocol.common.ClientboundCustomPayloadPacket(payload));
    }
""",
        )
        t = t.replace(
            "KeyMapping.Category.register(", "new KeyMapping.Category("
        ).replace("KeyBindingHelper.registerKeyBinding(", "(")
        t = t.replace(
            "    @Override\n    public void onInitialize() {",
            """    private void payloads(net.neoforged.neoforge.network.event.RegisterPayloadHandlersEvent event) {
        var registrar = event.registrar("1").optional();""",
        ).replace("PayloadTypeRegistry.playS2C().register", "registrar.playToClient")
        t = t.replace(
            "    @Override\n    public void onInitializeClient()",
            "    private void onInitializeClient()",
        )
        a = t.index("        ClientPlayNetworking.registerGlobalReceiver")
        b = t.index("        // Setup custom debug")
        c = t.index("        Map<DebugScreenProfile", b)
        e = t.index("        ClientCommandRegistrationCallback", c)
        handlers = (
            t[a:b]
            .replace("ClientPlayNetworking.registerGlobalReceiver", "event.register")
            .replace("context.client()", "Minecraft.getInstance()")
        )
        handlers = handlers.replace(
            'if (FabricLoader.getInstance().isModLoaded("voicechat")) {', "{"
        ).replace(
            "SimpleVoiceChatPlayback.play(payload);",
            'if (net.neoforged.fml.ModList.get().isLoaded("voicechat")) SimpleVoiceChatPlayback.play(payload);',
        )
        t = t[:a] + t[e:] + ""
        t = (
            t[:-1].rstrip()[:-1]
            + """
    private void handlers(net.neoforged.neoforge.client.network.event.RegisterClientPayloadHandlersEvent event) {
        event.register(FinishedServerTick.TYPE, (payload, context) -> {});

"""
            + handlers
            + """    }
    private void debugEntries(RegisterDebugEntriesEvent event) {
"""
            + file.read_text()
            .split("// Setup custom debug screen info")[1]
            .split("        Map<DebugScreenProfile")[0]
            .replace("DebugScreenEntries.register", "event.register")
            + """
        for (var profile : DebugScreenProfile.values()) event.includeInProfile(RECORDING_INFO_DEBUG_SCREEN_ID, profile, DebugScreenEntryStatus.IN_OVERLAY);
    }
}
"""
        )
        t = t.replace("ClientCommandManager.", "Commands.").replace(
            "FabricClientCommandSource", "net.minecraft.commands.CommandSourceStack"
        )
        for old, new in [
            (
                "ClientCommandRegistrationCallback.EVENT.register((dispatcher, registryAccess) -> {",
                "RegisterClientCommandsEvent event) -> { var dispatcher = event.getDispatcher();",
            ),
            (
                "CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {",
                "net.neoforged.neoforge.event.RegisterCommandsEvent event) -> { var dispatcher = event.getDispatcher();",
            ),
            (
                "ClientPlayConnectionEvents.JOIN.register((handler, sender, client) -> {",
                "ClientPlayerNetworkEvent.LoggingIn event) -> {",
            ),
        ]:
            t = t.replace(old, "NeoForge.EVENT_BUS.addListener((" + new)
        for side in ["Client", "Server"]:
            for when, phase in [("START", "Pre"), ("END", "Post")]:
                t = t.replace(
                    f"{side}TickEvents.{when}_{side.upper()}_TICK.register("
                    + ("minecraft" if side == "Client" else "minecraftServer")
                    + " -> {",
                    f"NeoForge.EVENT_BUS.addListener(({side}TickEvent.{phase} event) -> {{ "
                    + (
                        "var minecraft = Minecraft.getInstance();"
                        if side == "Client"
                        else "var minecraftServer = event.getServer();"
                    ),
                )
        t = (
            t[: t.index('        if (FabricLoader.getInstance().isModLoaded("bobby")')]
            + t[t.index("    }\n\n    private static void openNewScreen") :]
        )

        t = re.sub(
            r"        if \(FabricLoader.getInstance\(\).isDevelopmentEnvironment.*?\n        }",
            "",
            t,
            flags=re.S,
        )
    if f == "ModListHelper.java":
        t = (
            t[: t.index("        for (ModContainer")]
            + """        for (var mod : net.neoforged.fml.ModList.get().getMods()) map.put(mod.getModId(), mod.getVersion().toString());
"""
            + t[t.index("        return map;") :]
        )
    if f.endswith("ReplayGamePacketHandler.java"):
        t = (
            t[
                : t.index(
                    '        if (FabricLoader.getInstance().isModLoaded("starlight")'
                )
            ]
            + """        this.applyLightData(levelLightEngine, x, z, lightData);
"""
            + t[
                t.index(
                    "        ChunkPos chunkPos = chunk.getPos();",
                    t.index("if (FabricLoader"),
                ) :
            ]
        )
        t = (
            t[: t.index("    private static void extractStarlightData")]
            + t[t.index("    private void applyLightData") :]
        )
    t = re.sub(
        r"^import (net.fabricmc|ca.spottedleaf|com.moulberry.flashback.compat.Bobby|com.seibel.distanthorizons.core).*;\n|^.*BobbyUtil.add.*\n",
        "",
        t,
        flags=re.M,
    )
    t = t.replace(" implements UntrackedNetworkHandler", "").replace(
        "ServerPlayNetworking.send(", "com.moulberry.flashback.Flashback.send("
    )
    t = re.sub(
        r"ServerWorldEvents.\w+.invoker\(\).onWorld(Load|Unload)\(.*?, serverLevel\);",
        r"net.neoforged.neoforge.common.NeoForge.EVENT_BUS.post(new net.neoforged.neoforge.event.level.LevelEvent.\1(serverLevel));",
        t,
    )
    for k, v in [
        ("getGameDir()", "net.neoforged.fml.loading.FMLPaths.GAMEDIR.get()"),
        ("getConfigDir()", "net.neoforged.fml.loading.FMLPaths.CONFIGDIR.get()"),
        ("getRawGameVersion()", '"1.21.11"'),
        ("isModLoaded", "net.neoforged.fml.ModList.get().isLoaded"),
    ]:
        t = t.replace("FabricLoader.getInstance()." + k, v)
    dest = Path("port") / f
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(t)
m = json.loads((root / "resources/flashback.mixins.json").read_text())
m.pop("plugin")
for k in ("client", "mixins"):
    if k in m:
        m[k] = [
            v for v in m[k] if not v.startswith(("compat.fabric.", "compat.bobby."))
        ]
Path("flashback.mixins.json").write_text(json.dumps(m, indent=2))
for path in Path("port").rglob("*.java"):
    t = path.read_text()
    t = re.sub(
        "^import (com.replaymod|com.moulberry.flashback.mixin.compat).*;\n",
        "",
        t,
        flags=re.M,
    )
    t = re.sub(
        r"        if \(Flashback.isBobbyLoaded\).*?\n        }", "", t, flags=re.S
    )
    t = t.replace("protected void clearEntries()", "public void clearEntries()")
    if path.name in [
        "ReplayGamePacketHandler.java",
        "ReplayConfigurationPacketHandler.java",
    ]:
        t = t.rstrip()[:-1] + """
    // Recorded clientbound packets have no upstream peer.
    private final net.minecraft.network.Connection replayConnection = new net.minecraft.network.Connection(net.minecraft.network.protocol.PacketFlow.CLIENTBOUND);
    @Override public net.minecraft.network.Connection getConnection() { return replayConnection; }
    @Override public net.minecraft.network.PacketProcessor getPacketProcessor() { return replayServer.packetProcessor(); }
    @Override public net.neoforged.neoforge.network.connection.ConnectionType getConnectionType() { return net.neoforged.neoforge.network.connection.ConnectionType.OTHER; }
    @Override public void send(net.minecraft.network.protocol.Packet<?> ignored) {}
    @Override public void send(net.minecraft.network.protocol.common.custom.CustomPacketPayload ignored) {}
    @Override public void disconnect(net.minecraft.network.chat.Component reason) { replayServer.halt(false); }
}
"""
    path.write_text(t)
for path in Path("port/mixin").rglob("*.java"):
    path.write_text(
        path.read_text()
        .replace('"method_57065"', '"lambda$referenceHolderWithLifecycle$4"')
        .replace('"method_29437"', '"lambda$reloadResources$30"')
        .replace('"method_62214"', '"lambda$addMainPass$1"')
    )
p = Path("port/Flashback.java")
s = p.read_text()
line = "configElements = LatticeElements.fromAnnotations(FlashbackTextComponents.FLASHBACK_OPTIONS, config);"
p.write_text(
    s.replace(line, "").replace(
        "return Lattice.createConfigScreen",
        "if (configElements == null) "
        + line
        + "\n        return Lattice.createConfigScreen",
    )
)


p = Path("port/Flashback.java")
p.write_text(
    p.read_text().replace(
        "public Flashback(IEventBus bus) {",
        """public Flashback(IEventBus bus, net.neoforged.fml.ModContainer container) {
        container.registerExtensionPoint(net.neoforged.neoforge.client.gui.IConfigScreenFactory.class, (mod, parent) -> createConfigScreen(parent));""",
    )
)
m["client"].remove("language.MixinClientLanguage")
Path("flashback.mixins.json").write_text(json.dumps(m, indent=2))

# Prepare the viewer after saved data has loaded, before the login and
# abilities packets are created. Recorded FlashbackFakePlayers are separate.
def patch_once(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise RuntimeError(f"Unexpected replay camera patch target in {path}: {before}")
    path.write_text(source.replace(before, after))


server = Path("port/playback/ReplayServer.java")
place = "super.placeNewPlayer(connection, serverPlayer, commonListenerCookie);"
patch_once(server, place, """if (serverPlayer instanceof ReplayPlayer viewer) {
                    viewer.gameMode.setGameModeForPlayer(net.minecraft.world.level.GameType.SPECTATOR, null);
                    viewer.setDeltaMovement(net.minecraft.world.phys.Vec3.ZERO);
                    viewer.resetFallDistance();
                }
                """ + place)

# Keep the initial follow request pending when a teleport is rejected.
patch_once(server, """replayViewer.followLocalPlayerNextTick = false;
                replayViewer.teleportTo(currentLevel, follow.getX(), follow.getY(), follow.getZ(), Set.of(),
                    follow.getYRot(), follow.getXRot(), false);""",
"""replayViewer.followLocalPlayerNextTick = !replayViewer.teleportTo(
                    currentLevel, follow.getX(), follow.getY(), follow.getZ(), Set.of(),
                    follow.getYRot(), follow.getXRot(), false);""")

# Repair lost flight before both vanilla travel and EnhancedFlight. Only
# suppress gravity for the spectator camera while this replay is active.
movement = Path("port/mixin/movement/MixinPlayerEntity.java")
travel = "public void travel(Vec3 movementInput, CallbackInfo ci) {"
marker = '@Inject(method="travel", at=@At(value = "HEAD"), cancellable = true)'
patch_once(movement, marker, """@org.spongepowered.asm.mixin.Unique
    private boolean flashback$ownsNoGravity;

    """ + marker)
patch_once(movement, travel, travel + """
        if ((Object)this instanceof LocalPlayer viewer) {
            var client = net.minecraft.client.Minecraft.getInstance();
            boolean freeCamera = viewer == client.player && client.gameMode != null
                && client.gameMode.isSpectator() && Flashback.getReplayServer() != null
                && !viewer.isPassenger() && client.getCameraEntity() == viewer;
            if (freeCamera) {
                var abilities = viewer.getAbilities();
                if (!abilities.flying || !abilities.mayfly) {
                    abilities.mayfly = true;
                    abilities.flying = true;
                    if (viewer.getDeltaMovement().y < 0 && !viewer.input.keyPresses.shift()) {
                        viewer.setDeltaMovement(viewer.getDeltaMovement().with(
                            net.minecraft.core.Direction.Axis.Y, 0.0));
                    }
                }
                if (!viewer.isNoGravity()) {
                    viewer.setNoGravity(true);
                    this.flashback$ownsNoGravity = true;
                }
                viewer.resetFallDistance();
            } else if (this.flashback$ownsNoGravity) {
                viewer.setNoGravity(false);
                this.flashback$ownsNoGravity = false;
            }
        }""")

# Independent optional microphone and application tracks.
import shutil
capture_dir = Path("port/capture")
capture_dir.mkdir(exist_ok=True)
for source in (Path(__file__).resolve().parent / "src").glob("*.java"):
    shutil.copyfile(source, capture_dir / source.name)

config = Path("port/configuration/FlashbackConfigV1.java")
category = "public static class SubcategoryRecording {"
patch_once(config, category, category + """
        @LatticeOption(title="flashback.capture.mic", description="!!.description")
        @LatticeWidgetButton
        public boolean captureMic = false;
        @LatticeOption(title="flashback.capture.app", description="!!.description")
        @LatticeWidgetButton
        public boolean captureApp = false;
        @LatticeOption(title="flashback.capture.name", description="!!.description")
        @LatticeWidgetTextField
        public String captureAppName = "Discord";
        @LatticeOption(title="flashback.capture.micVolume", description="!!.description")
        @LatticeIntRange(min=0,max=100,step=5,clampMin=0,clampMax=100,clampStep=1)
        @LatticeWidgetSlider
        public int micVolume = 100;
        @LatticeOption(title="flashback.capture.appVolume", description="!!.description")
        @LatticeIntRange(min=0,max=100,step=5,clampMin=0,clampMax=100,clampStep=1)
        @LatticeWidgetSlider
        public int appVolume = 100;
""")
saver = Path("port/io/AsyncReplaySaver.java")
patch_once(saver, "private final Path recordFolder;", """private final Path recordFolder;
    public Path audioFolder() { return this.recordFolder; }""")
rec = Path("port/record/Recorder.java")
patch_once(rec, "private final AsyncReplaySaver asyncReplaySaver;", """private final AsyncReplaySaver asyncReplaySaver;
    private final com.moulberry.flashback.capture.AudioCapture capture;""")
patch_once(rec, "this.metadata.worldName = worldName;", """this.metadata.worldName = worldName;
        capture = new com.moulberry.flashback.capture.AudioCapture(asyncReplaySaver, asyncReplaySaver.audioFolder());""")
patch_once(rec, "this.finishedPausing |= this.wasPaused", """capture.tick(wroteNewTick);
        this.finishedPausing |= this.wasPaused""")
patch_once(rec, "this.isPaused = paused;", """this.isPaused = paused;
        if (paused) capture.pause();""")
patch_once(rec, "return this.asyncReplaySaver.finish();", """capture.close();
        return this.asyncReplaySaver.finish();""")
patch_once(Path("port/record/ReplayExporter.java"), "zipOut.close();", """com.moulberry.flashback.capture.PcmTrack.archive(recordFolder, zipOut);
            zipOut.close();""")
patch_once(server, "private FileSystem playbackFileSystem;", """private FileSystem playbackFileSystem;
    public final com.moulberry.flashback.capture.ReplayAudio capturedAudio;""")
patch_once(server, "this.playbackFileSystem = info.playbackFileSystem();", """this.playbackFileSystem = info.playbackFileSystem();
        capturedAudio = new com.moulberry.flashback.capture.ReplayAudio(this.playbackFileSystem);""")
preview = Path("port/mixin/MixinMinecraft.java")
anchor = "editorState.applyKeyframes(new MinecraftKeyframeHandler((Minecraft) (Object) this), (float) replayServer.getPartialReplayTick());"
patch_once(preview, anchor, anchor + """
                if (!paused) replayServer.capturedAudio.preview(replayServer.getPartialReplayTick());""")
patch_once(Path("port/mixin/audio/MixinSoundEngine.java"), "FlashbackAudioManager.invalidateLoadedBuffers();", """FlashbackAudioManager.invalidateLoadedBuffers();
        var replay = Flashback.getReplayServer();
        if (replay != null && replay.capturedAudio != null) replay.capturedAudio.invalidate();""")
manager = Path("port/sound/FlashbackAudioManager.java")
patch_once(manager, """if (!instance.claimed) {
                instance.channelHandle.execute(Channel::stop);
            }
            instance.claimed = false;
        }""", """if (!instance.claimed && instance.channelHandle != null) {
                instance.channelHandle.execute(Channel::stop);
            }
        }
        instances.removeIf(instance -> !instance.claimed || instance.channelHandle == null);
        for (var instance : instances) instance.claimed = false;""")
export = Path("port/exporting/ExportJob.java")
anchor = "SOFTLoopback.alcRenderSamplesSOFT(device, audioBuffer, renderSamples);"
patch_once(export, anchor, anchor + """
                if (!frozen) {
                    double next = tickIndex + 1 < ticks.size() ? ticks.get(tickIndex + 1).serverTick
                            : currentTickDouble + 20.0 / this.settings.framerate();
                    replayServer.capturedAudio.mix(audioBuffer, channels, renderSamples,
                            this.settings.startTick() + currentTickDouble, this.settings.startTick() + next);
                }""")
