package dev.dontcare.ui.cloud

import android.content.Context
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Lock
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.dontcare.ui.home.MuseTones
import dev.dontcare.ui.muse.MuseTopAppBar
import dev.dontcare.ui.muse.NmBrandMark
import java.security.MessageDigest
import java.security.SecureRandom
import android.util.Base64

const val ROUTE_CLOUD_SIGN_IN = "dontcare/cloud/sign-in"
const val ROUTE_CLOUD_ACCOUNT = "dontcare/cloud/account"

internal object DontCareLocalAuth {
    private const val PREFS = "dontcare_local_auth"
    private const val KEY_EMAIL = "email"
    private const val KEY_HASH = "password_hash"
    private const val KEY_SALT = "password_salt"
    private const val KEY_LOGGED_IN = "logged_in"
    private const val KEY_FAILS = "failed_attempts"
    private const val KEY_LOCK_UNTIL = "lock_until_ms"
    private const val MAX_ATTEMPTS = 5
    private const val LOCK_MS = 60_000L

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private fun hashPassword(password: String, saltB64: String): String {
        val md = MessageDigest.getInstance("SHA-256")
        md.update(Base64.decode(saltB64, Base64.NO_WRAP))
        repeat(12000) {
            md.update(password.toByteArray(Charsets.UTF_8))
        }
        return Base64.encodeToString(md.digest(), Base64.NO_WRAP)
    }

    fun hasAccount(context: Context): Boolean = !prefs(context).getString(KEY_EMAIL, null).isNullOrBlank()

    fun isLoggedIn(context: Context): Boolean = prefs(context).getBoolean(KEY_LOGGED_IN, false)

    fun email(context: Context): String = prefs(context).getString(KEY_EMAIL, "") ?: ""

    fun createOrSignIn(context: Context, rawEmail: String, password: String): String? {
        val p = prefs(context)
        val now = System.currentTimeMillis()
        val lockUntil = p.getLong(KEY_LOCK_UNTIL, 0L)
        if (now < lockUntil) {
            val sec = ((lockUntil - now) / 1000L).coerceAtLeast(1L)
            return "Too many attempts. Try again in ${sec}s."
        }
        val cleanEmail = rawEmail.trim().lowercase()
        if (!cleanEmail.contains("@") || !cleanEmail.contains(".")) {
            return "Enter a valid email address as your local identifier."
        }
        if (password.length < 6) {
            return "Password must be at least 6 characters."
        }
        val existingEmail = p.getString(KEY_EMAIL, null)
        val existingSalt = p.getString(KEY_SALT, null)
        val existingHash = p.getString(KEY_HASH, null)

        if (existingEmail.isNullOrBlank() || existingSalt.isNullOrBlank() || existingHash.isNullOrBlank()) {
            val saltBytes = ByteArray(16)
            SecureRandom().nextBytes(saltBytes)
            val salt = Base64.encodeToString(saltBytes, Base64.NO_WRAP)
            val hash = hashPassword(password, salt)
            p.edit()
                .putString(KEY_EMAIL, cleanEmail)
                .putString(KEY_SALT, salt)
                .putString(KEY_HASH, hash)
                .putBoolean(KEY_LOGGED_IN, true)
                .putInt(KEY_FAILS, 0)
                .putLong(KEY_LOCK_UNTIL, 0L)
                .apply()
            return null
        }

        if (cleanEmail != existingEmail || hashPassword(password, existingSalt) != existingHash) {
            val fails = p.getInt(KEY_FAILS, 0) + 1
            val editor = p.edit().putInt(KEY_FAILS, fails)
            if (fails >= MAX_ATTEMPTS) {
                editor.putLong(KEY_LOCK_UNTIL, now + LOCK_MS).putInt(KEY_FAILS, 0)
                editor.apply()
                return "Too many failed attempts. Locked for 60 seconds."
            }
            editor.apply()
            return "Incorrect local email or password (${MAX_ATTEMPTS - fails} attempts left)."
        }

        p.edit().putBoolean(KEY_LOGGED_IN, true).putInt(KEY_FAILS, 0).putLong(KEY_LOCK_UNTIL, 0L).apply()
        return null
    }

    fun signOut(context: Context) {
        prefs(context).edit().putBoolean(KEY_LOGGED_IN, false).apply()
    }

    fun deleteAccount(context: Context) {
        prefs(context).edit().clear().apply()
    }
}

/**
 * DON'T CARE independent local-only account screen.
 * Replaces the original creator's cloud sign-in flow completely.
 * No external account server, no OTP, no credits, no sync.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CloudSignInScreen(
    onBack: () -> Unit,
    onSignedIn: () -> Unit,
) {
    val context = LocalContext.current
    val existing = remember { DontCareLocalAuth.hasAccount(context) }
    var email by remember { mutableStateOf(if (existing) DontCareLocalAuth.email(context) else "") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    Column(modifier = Modifier.fillMaxSize()) {
        MuseTopAppBar(
            title = { Text(if (existing) "Local Sign In" else "Local Account", fontWeight = FontWeight.SemiBold) },
            navigationIcon = {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Back")
                }
            },
        )
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 20.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            NmBrandMark(size = 88.dp)
            Spacer(Modifier.height(16.dp))
            Text(
                text = "DON'T CARE",
                fontSize = 24.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = if (existing) {
                    "Unlock your local profile on this device."
                } else {
                    "Create a local-only account stored strictly on this phone."
                },
                fontSize = 14.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(20.dp))

            Surface(
                shape = RoundedCornerShape(18.dp),
                color = MuseTones.fill,
                border = BorderStroke(1.dp, MuseTones.hairline),
                modifier = Modifier.fillMaxWidth().widthIn(max = 420.dp),
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.Top,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Icon(
                        Icons.Outlined.Lock,
                        contentDescription = null,
                        tint = MuseTones.action,
                    )
                    Text(
                        text = "Your email is only a local identifier on this device — it is not email-verified and never sent to any external account server. Local and API models work without any subscription or credit balance.",
                        fontSize = 12.sp,
                        lineHeight = 17.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }

            Spacer(Modifier.height(18.dp))

            OutlinedTextField(
                value = email,
                onValueChange = { email = it; error = null },
                label = { Text("Email (local identifier)") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth().widthIn(max = 420.dp),
            )
            Spacer(Modifier.height(12.dp))
            OutlinedTextField(
                value = password,
                onValueChange = { password = it; error = null },
                label = { Text("Password") },
                singleLine = true,
                visualTransformation = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                trailingIcon = {
                    IconButton(onClick = { showPassword = !showPassword }) {
                        Icon(
                            if (showPassword) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                            contentDescription = if (showPassword) "Hide password" else "Show password",
                        )
                    }
                },
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth().widthIn(max = 420.dp),
            )

            if (error != null) {
                Spacer(Modifier.height(10.dp))
                Text(
                    text = error!!,
                    color = MaterialTheme.colorScheme.error,
                    fontSize = 13.sp,
                    modifier = Modifier.fillMaxWidth().widthIn(max = 420.dp),
                )
            }

            Spacer(Modifier.height(20.dp))
            Button(
                onClick = {
                    val err = DontCareLocalAuth.createOrSignIn(context, email, password)
                    if (err != null) {
                        error = err
                    } else {
                        onSignedIn()
                    }
                },
                shape = RoundedCornerShape(16.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MuseTones.action,
                    contentColor = Color.White,
                ),
                modifier = Modifier.fillMaxWidth().widthIn(max = 420.dp).height(50.dp),
            ) {
                Text(
                    text = if (existing) "Unlock Local Account" else "Create Local Account",
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold,
                )
            }

            Spacer(Modifier.height(12.dp))
            OutlinedButton(
                onClick = onSignedIn,
                shape = RoundedCornerShape(16.dp),
                modifier = Modifier.fillMaxWidth().widthIn(max = 420.dp).height(48.dp),
            ) {
                Text("Continue directly without account", fontSize = 14.sp)
            }
        }
    }
}
