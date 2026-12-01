package com.winlator.core;

import org.json.JSONObject;

import java.io.File;
import java.util.Locale;

/** Per-container FEXCore settings for the native ARM64EC Proton launch path. */
public final class BionicFexCoreManager {
    public static final String STABILITY = "STABILITY";
    public static final String COMPATIBILITY = "COMPATIBILITY";
    public static final String INTERMEDIATE = "INTERMEDIATE";
    public static final String PERFORMANCE = "PERFORMANCE";
    public static final String EXTREME = "EXTREME";

    private BionicFexCoreManager() {}

    public static EnvVars getEnvVars(String preset) {
        EnvVars vars = new EnvVars();
        String id = preset == null ? INTERMEDIATE : preset.toUpperCase(Locale.ROOT);
        if (STABILITY.equals(id)) {
            set(vars, "1", "1", "1", "1", "0", "0");
        } else if (COMPATIBILITY.equals(id)) {
            set(vars, "1", "1", "1", "1", "0", "1");
        } else if (INTERMEDIATE.equals(id)) {
            set(vars, "1", "0", "0", "1", "1", "1");
        } else if (PERFORMANCE.equals(id) || EXTREME.equals(id)) {
            set(vars, "0", "0", "0", "0", "1", "1");
        } else {
            throw new IllegalArgumentException("Unsupported FEXCore preset: " + id);
        }
        if (EXTREME.equals(id)) {
            vars.put("FEX_SMALLTSCSCALE", "1");
            vars.put("FEX_VOLATILEMETADATA", "1");
        }
        return vars;
    }

    private static void set(EnvVars vars, String tso, String vector, String memcpy,
                            String halfBarrier, String x87, String multiblock) {
        vars.put("FEX_TSOENABLED", tso);
        vars.put("FEX_VECTORTSOENABLED", vector);
        vars.put("FEX_MEMCPYSETTSOENABLED", memcpy);
        vars.put("FEX_HALFBARRIERTSOENABLED", halfBarrier);
        vars.put("FEX_X87REDUCEDPRECISION", x87);
        vars.put("FEX_MULTIBLOCK", multiblock);
    }

    public static boolean writeContainerConfig(File containerRoot, EnvVars options) {
        try {
            JSONObject config = new JSONObject();
            JSONObject values = new JSONObject();
            for (String name : options) {
                String option = name.startsWith("FEX_") ? name.substring(4) : name;
                values.put(option, options.get(name));
            }
            config.put("Config", values);
            File directory = new File(containerRoot, ".fex-emu");
            if (!directory.isDirectory() && !directory.mkdirs()) return false;
            return FileUtils.writeString(new File(directory, "Config.json"), config.toString(2));
        } catch (Exception e) {
            return false;
        }
    }

    public static boolean stage(ContextCompat context, String version, File containerRoot) {
        return BionicRuntimeInstaller.stageFexCore(context.context(), version, containerRoot);
    }

    /** Small adapter so this class does not need to retain an Android Activity. */
    public static final class ContextCompat {
        private final android.content.Context value;
        public ContextCompat(android.content.Context value) { this.value = value; }
        android.content.Context context() { return value; }
    }
}
