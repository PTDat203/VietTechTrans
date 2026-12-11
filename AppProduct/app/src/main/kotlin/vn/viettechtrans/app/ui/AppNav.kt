package vn.viettechtrans.app.ui

import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.dropUnlessResumed
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import kotlinx.coroutines.flow.filterNotNull
import vn.viettechtrans.app.AppContainer
import vn.viettechtrans.app.ui.conversation.ConversationScreen
import vn.viettechtrans.app.ui.manual.ManualScreen
import vn.viettechtrans.app.ui.settings.SettingsScreen
import vn.viettechtrans.app.ui.translate.TranslateScreen

/**
 * Screens. Like a chat app, the conversation is the home screen; the ☰ panel lists saved
 * conversations and opens the other screens, which have a back arrow (no bottom bar, DR-09).
 * [route] of a screen doubles as its section id in the manual.
 */
enum class Screen(val route: String) {
    CONVERSATION("conversation"),
    TRANSLATE("translate"),
    SETTINGS("settings"),
    MANUAL("manual/{section}"),
}

private fun NavHostController.openManual(section: String) = navigate("manual/$section")

/**
 * [action] for a button of the screen being composed, ignored unless that screen is the resumed one.
 * Without it a quick second tap on ← (while the screen is still sliding away) popped the
 * conversation too and left a blank screen; a double tap on a ☰ item opened the screen twice.
 */
@Composable
private fun whileResumed(action: () -> Unit): () -> Unit = dropUnlessResumed(block = action)

@Composable
fun VttApp(container: AppContainer) {
    val nav = rememberNavController()
    // Text or a picture from another app, or a launcher shortcut: the Dịch nhanh screen takes it.
    LaunchedEffect(nav) {
        container.incoming.pending.filterNotNull().collect {
            if (nav.currentDestination?.route != Screen.TRANSLATE.route) {
                nav.navigate(Screen.TRANSLATE.route) { launchSingleTop = true }
            }
        }
    }
    // Surface root so text without an explicit color follows the theme (onBackground in dark mode).
    Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        NavHost(navController = nav, startDestination = Screen.CONVERSATION.route) {
            // Each destination wraps its callbacks itself: whileResumed reads the lifecycle of the
            // NavBackStackEntry being composed.
            composable(Screen.CONVERSATION.route) {
                ConversationScreen(
                    container,
                    onOpenTranslate = whileResumed { nav.navigate(Screen.TRANSLATE.route) },
                    onOpenSettings = whileResumed { nav.navigate(Screen.SETTINGS.route) },
                    // From the ☰ panel the manual opens at its beginning.
                    onOpenManual = whileResumed { nav.openManual("top") },
                )
            }
            composable(Screen.TRANSLATE.route) {
                TranslateScreen(
                    container,
                    onBack = whileResumed { nav.popBackStack() },
                    onHelp = whileResumed { nav.openManual(Screen.TRANSLATE.route) },
                )
            }
            composable(Screen.SETTINGS.route) {
                SettingsScreen(
                    container,
                    onBack = whileResumed { nav.popBackStack() },
                    onHelp = whileResumed { nav.openManual(Screen.SETTINGS.route) },
                )
            }
            composable(Screen.MANUAL.route) { entry ->
                ManualScreen(section = entry.arguments?.getString("section"), onBack = whileResumed { nav.popBackStack() })
            }
        }
    }
}
