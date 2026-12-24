package com.orangeview.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.sp
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.orangeview.app.ui.ConfigScreen
import com.orangeview.app.ui.DashboardScreen
import com.orangeview.app.ui.EventsScreen
import com.orangeview.app.ui.OrangeViewTheme
import com.orangeview.app.ui.RecordingsScreen
import com.orangeview.app.ui.Surface1

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            OrangeViewTheme {
                AppRoot()
            }
        }
    }
}

private data class Tab(val route: String, val label: String, val icon: androidx.compose.ui.graphics.vector.ImageVector)

private val TABS = listOf(
    Tab("painel", "Painel", Icons.Filled.Videocam),
    Tab("eventos", "Eventos", Icons.Filled.Notifications),
    Tab("gravacoes", "Gravações", Icons.Filled.Movie),
    Tab("ajustes", "Ajustes", Icons.Filled.Settings),
)

@Composable
fun AppRoot() {
    val nav = rememberNavController()
    val currentRoute = nav.currentBackStackEntryAsState().value?.destination?.route

    Scaffold(
        containerColor = androidx.compose.ui.graphics.Color(0xFF0B0D12),
        bottomBar = {
            NavigationBar(containerColor = Surface1) {
                TABS.forEach { tab ->
                    NavigationBarItem(
                        selected = currentRoute == tab.route,
                        onClick = {
                            nav.navigate(tab.route) {
                                popUpTo(nav.graph.startDestinationId) { saveState = true }
                                launchSingleTop = true
                                restoreState = true
                            }
                        },
                        icon = { Icon(tab.icon, contentDescription = tab.label) },
                        label = { Text(tab.label, fontSize = 11.sp) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = androidx.compose.ui.graphics.Color.White,
                            selectedTextColor = com.orangeview.app.ui.Orange,
                            unselectedIconColor = com.orangeview.app.ui.Muted,
                            unselectedTextColor = com.orangeview.app.ui.Muted,
                            indicatorColor = com.orangeview.app.ui.Orange.copy(alpha = 0.25f),
                        ),
                    )
                }
            }
        },
    ) { pad ->
        NavHost(
            navController = nav,
            startDestination = "painel",
            modifier = Modifier.padding(pad),
        ) {
            composable("painel") { DashboardScreen() }
            composable("eventos") { EventsScreen() }
            composable("gravacoes") { RecordingsScreen() }
            composable("ajustes") { ConfigScreen() }
        }
    }
}
