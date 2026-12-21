package ca.library.legacy;

import org.eclipse.jetty.server.Server;
import org.eclipse.jetty.servlet.ServletContextHandler;
import org.eclipse.jetty.servlet.ServletHolder;

import javax.servlet.http.HttpServlet;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;

/**
 * Legacy Java 11 monolith entry point: embedded Jetty + one servlet + JDBC.
 * No authentication here: the strangler gateway owns auth in the target state.
 */
public final class LegacyServer {
    private LegacyServer() {
    }

    public static void main(String[] args) throws Exception {
        int port = LegacyConfig.INSTANCE.port;
        Server server = new Server(port);
        ServletContextHandler context = new ServletContextHandler(ServletContextHandler.SESSIONS);
        context.setContextPath("/");
        context.addServlet(new ServletHolder(new LegacyApiServlet()), "/legacy/api/*");
        context.addServlet(new ServletHolder(new HealthServlet()), "/health");
        server.setHandler(context);
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            try {
                server.stop();
            } catch (Exception ignored) {
                // Legacy shutdown handling is best-effort only.
            }
        }));
        server.start();
        System.out.println("Legacy monolith listening on port " + port);
        server.join();
    }

    public static final class HealthServlet extends HttpServlet {
        private static final long serialVersionUID = 1L;

        @Override
        protected void doGet(HttpServletRequest req, HttpServletResponse resp) throws IOException {
            resp.setStatus(200);
            resp.setContentType("application/json");
            resp.getWriter().write("{\"status\":\"UP\",\"component\":\"legacy-monolith\"}");
        }
    }
}
