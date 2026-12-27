package io.github.nanomuse.fire

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import com.openminis.app.MainActivity
import com.openminis.app.R
import java.util.Calendar

/**
 * Fire — Auto-Wake Task Scheduler.
 *
 * Unlike PRoot `crond` or `nohup` loops (which stop when Android suspends the app),
 * Fire uses Android's AlarmManager (`setExactAndAllowWhileIdle` with graceful fallback)
 * to wake the device briefly, post a Fire launch notification, and open/trigger the task.
 */
object FireWakeScheduler {
    private const val PREFS = "dontcare_fire_prefs"
    private const val KEY_ENABLED = "fire_enabled"
    private const val KEY_LOCAL_MODELS = "local_qwen_deepseek_enabled"
    private const val KEY_TASK_PROMPT = "fire_task_prompt"
    private const val KEY_HOUR = "fire_hour"
    private const val KEY_MINUTE = "fire_minute"
    const val CHANNEL_ID = "fire_autowake"
    const val ACTION_FIRE_WAKE = "io.github.nanomuse.fire.ACTION_WAKE"
    private const val REQUEST_CODE = 4201

    fun isEnabled(context: Context): Boolean =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_ENABLED, false)

    fun setEnabled(context: Context, enabled: Boolean) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        prefs.edit().putBoolean(KEY_ENABLED, enabled).apply()
        if (enabled) {
            scheduleDaily(
                context,
                prefs.getInt(KEY_HOUR, 8),
                prefs.getInt(KEY_MINUTE, 0),
                prefs.getString(KEY_TASK_PROMPT, "Run scheduled Fire check-in").orEmpty(),
            )
        } else {
            cancel(context)
        }
    }

    fun isLocalModelsEnabled(context: Context): Boolean =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(KEY_LOCAL_MODELS, true)

    fun setLocalModelsEnabled(context: Context, enabled: Boolean) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putBoolean(KEY_LOCAL_MODELS, enabled).apply()
    }

    fun nextLabel(context: Context): String {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val hour = prefs.getInt(KEY_HOUR, 8)
        val min = prefs.getInt(KEY_MINUTE, 0)
        return String.format("Daily %02d:%02d · Wake & run automatically", hour, min)
    }

    fun scheduleDaily(context: Context, hour: Int, minute: Int, prompt: String) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putBoolean(KEY_ENABLED, true)
            .putInt(KEY_HOUR, hour.coerceIn(0, 23))
            .putInt(KEY_MINUTE, minute.coerceIn(0, 59))
            .putString(KEY_TASK_PROMPT, prompt.trim())
            .apply()

        val alarm = context.getSystemService(Context.ALARM_SERVICE) as? AlarmManager ?: return
        val intent = Intent(context, FireWakeReceiver::class.java).apply {
            action = ACTION_FIRE_WAKE
            putExtra("task_prompt", prompt)
        }
        val pi = PendingIntent.getBroadcast(
            context,
            REQUEST_CODE,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val cal = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, hour.coerceIn(0, 23))
            set(Calendar.MINUTE, minute.coerceIn(0, 59))
            set(Calendar.SECOND, 0)
            set(Calendar.MILLISECOND, 0)
            if (timeInMillis <= System.currentTimeMillis()) add(Calendar.DAY_OF_YEAR, 1)
        }

        val canExact = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            alarm.canScheduleExactAlarms()
        } else true

        if (canExact) {
            alarm.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cal.timeInMillis, pi)
        } else {
            alarm.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cal.timeInMillis, pi)
        }
    }

    fun cancel(context: Context) {
        val alarm = context.getSystemService(Context.ALARM_SERVICE) as? AlarmManager ?: return
        val intent = Intent(context, FireWakeReceiver::class.java).apply { action = ACTION_FIRE_WAKE }
        val pi = PendingIntent.getBroadcast(
            context,
            REQUEST_CODE,
            intent,
            PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE,
        ) ?: return
        alarm.cancel(pi)
    }
}

class FireWakeReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != FireWakeScheduler.ACTION_FIRE_WAKE) return
        val pm = context.getSystemService(Context.POWER_SERVICE) as? PowerManager
        val wake = pm?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "dontcare:FireWake")
        wake?.acquire(15_000L)
        try {
            val prompt = intent.getStringExtra("task_prompt")?.takeIf { it.isNotBlank() }
                ?: "Fire task ready to run"
            val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
            if (nm != null) {
                nm.createNotificationChannel(
                    NotificationChannel(
                        FireWakeScheduler.CHANNEL_ID,
                        "Fire Auto-Wake",
                        NotificationManager.IMPORTANCE_HIGH,
                    )
                )
                val open = PendingIntent.getActivity(
                    context,
                    4202,
                    Intent(context, MainActivity::class.java).apply {
                        flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                        putExtra("fire_task_prompt", prompt)
                    },
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                )
                val note = NotificationCompat.Builder(context, FireWakeScheduler.CHANNEL_ID)
                    .setSmallIcon(R.mipmap.ic_launcher)
                    .setContentTitle("Fire woke up your agent")
                    .setContentText(prompt)
                    .setPriority(NotificationCompat.PRIORITY_HIGH)
                    .setAutoCancel(true)
                    .setContentIntent(open)
                    .build()
                nm.notify(4202, note)
            }
            // Re-arm for the next day if Fire stays enabled.
            if (FireWakeScheduler.isEnabled(context)) {
                val prefs = context.getSharedPreferences("dontcare_fire_prefs", Context.MODE_PRIVATE)
                FireWakeScheduler.scheduleDaily(
                    context,
                    prefs.getInt("fire_hour", 8),
                    prefs.getInt("fire_minute", 0),
                    prompt,
                )
            }
        } finally {
            if (wake?.isHeld == true) runCatching { wake.release() }
        }
    }
}
